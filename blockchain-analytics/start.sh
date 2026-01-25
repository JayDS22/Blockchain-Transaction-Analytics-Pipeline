#!/bin/bash
set -e

GREEN='\033[0;32m'
BLUE='\033[0;34m'
NC='\033[0m'

echo -e "${BLUE}"
echo "╔══════════════════════════════════════════════════════════════╗"
echo "║         Blockchain Analytics Pipeline v1.0.0                  ║"
echo "╚══════════════════════════════════════════════════════════════╝"
echo -e "${NC}"

COMPOSE_CMD="docker compose"
command -v docker-compose &> /dev/null && COMPOSE_CMD="docker-compose"

case "${1:-start}" in
    start)
        [ ! -f .env ] && cp .env.example .env 2>/dev/null || true
        echo "Starting services..."
        $COMPOSE_CMD up -d
        echo ""
        echo -e "${GREEN}Services started!${NC}"
        echo ""
        echo "  📊 Dashboard UI:     http://localhost:3000"
        echo "  🔌 API Server:       http://localhost:8000"
        echo "  📚 API Docs:         http://localhost:8000/docs"
        echo "  📈 Grafana:          http://localhost:3001  (admin/admin)"
        echo "  📦 Kafka UI:         http://localhost:8080"
        echo ""
        ;;
    stop)
        echo "Stopping services..."
        $COMPOSE_CMD down
        echo "Services stopped."
        ;;
    restart)
        $0 stop
        $0 start
        ;;
    logs)
        $COMPOSE_CMD logs -f ${2:-}
        ;;
    status)
        $COMPOSE_CMD ps
        ;;
    *)
        echo "Usage: $0 {start|stop|restart|logs|status}"
        exit 1
        ;;
esac
