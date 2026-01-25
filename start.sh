#!/bin/bash
# =============================================================================
# Blockchain Analytics Pipeline - Startup Script
# =============================================================================

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Print banner
echo -e "${BLUE}"
echo "╔══════════════════════════════════════════════════════════════╗"
echo "║         Blockchain Analytics Pipeline v1.0.0                  ║"
echo "║         Production-grade Transaction Analytics & ML           ║"
echo "╚══════════════════════════════════════════════════════════════╝"
echo -e "${NC}"

# Function to print status
print_status() {
    echo -e "${GREEN}[✓]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[!]${NC} $1"
}

print_error() {
    echo -e "${RED}[✗]${NC} $1"
}

# Check for Docker
check_docker() {
    if ! command -v docker &> /dev/null; then
        print_error "Docker is not installed. Please install Docker first."
        exit 1
    fi
    
    if ! command -v docker-compose &> /dev/null && ! docker compose version &> /dev/null; then
        print_error "Docker Compose is not installed. Please install Docker Compose first."
        exit 1
    fi
    
    print_status "Docker is installed"
}

# Start services
start_services() {
    echo ""
    echo -e "${BLUE}Starting services...${NC}"
    
    # Use docker compose (v2) if available, otherwise docker-compose (v1)
    if docker compose version &> /dev/null; then
        COMPOSE_CMD="docker compose"
    else
        COMPOSE_CMD="docker-compose"
    fi
    
    # Create .env if it doesn't exist
    if [ ! -f .env ]; then
        print_warning ".env file not found, creating from .env.example"
        cp .env.example .env
    fi
    
    # Start infrastructure services first
    echo ""
    echo "Starting infrastructure (Kafka, PostgreSQL, Redis, MinIO)..."
    $COMPOSE_CMD up -d zookeeper kafka postgres redis minio
    
    # Wait for services to be ready
    echo ""
    echo "Waiting for services to be ready..."
    sleep 10
    
    # Start monitoring
    echo ""
    echo "Starting monitoring (Prometheus, Grafana)..."
    $COMPOSE_CMD up -d prometheus grafana
    
    # Start API
    echo ""
    echo "Starting API server..."
    $COMPOSE_CMD up -d api
    
    # Start UI
    echo ""
    echo "Starting UI dashboard..."
    $COMPOSE_CMD up -d ui
    
    # Start Kafka UI
    echo ""
    echo "Starting Kafka UI..."
    $COMPOSE_CMD up -d kafka-ui
    
    print_status "All services started"
}

# Show service URLs
show_urls() {
    echo ""
    echo -e "${BLUE}═══════════════════════════════════════════════════════════════${NC}"
    echo -e "${GREEN}Services are running!${NC}"
    echo -e "${BLUE}═══════════════════════════════════════════════════════════════${NC}"
    echo ""
    echo "  📊 Dashboard UI:     http://localhost:3000"
    echo "  🔌 API Server:       http://localhost:8000"
    echo "  📚 API Docs:         http://localhost:8000/docs"
    echo "  📈 Grafana:          http://localhost:3001  (admin/admin)"
    echo "  📉 Prometheus:       http://localhost:9090"
    echo "  📦 Kafka UI:         http://localhost:8080"
    echo "  🗄️  MinIO Console:    http://localhost:9001  (minioadmin/minioadmin)"
    echo ""
    echo -e "${BLUE}═══════════════════════════════════════════════════════════════${NC}"
    echo ""
    echo "To view logs: docker-compose logs -f [service]"
    echo "To stop:      docker-compose down"
    echo ""
}

# Stop services
stop_services() {
    echo ""
    echo -e "${YELLOW}Stopping all services...${NC}"
    
    if docker compose version &> /dev/null; then
        docker compose down
    else
        docker-compose down
    fi
    
    print_status "All services stopped"
}

# Main
case "${1:-start}" in
    start)
        check_docker
        start_services
        show_urls
        ;;
    stop)
        stop_services
        ;;
    restart)
        stop_services
        start_services
        show_urls
        ;;
    logs)
        if docker compose version &> /dev/null; then
            docker compose logs -f ${2:-}
        else
            docker-compose logs -f ${2:-}
        fi
        ;;
    status)
        if docker compose version &> /dev/null; then
            docker compose ps
        else
            docker-compose ps
        fi
        ;;
    *)
        echo "Usage: $0 {start|stop|restart|logs|status}"
        echo ""
        echo "Commands:"
        echo "  start   - Start all services"
        echo "  stop    - Stop all services"
        echo "  restart - Restart all services"
        echo "  logs    - View logs (optionally specify service)"
        echo "  status  - Show service status"
        exit 1
        ;;
esac
