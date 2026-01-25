# =============================================================================
# Blockchain Analytics Pipeline - Makefile
# =============================================================================

.PHONY: help install dev test lint format clean docker-build docker-up docker-down api ui

# Default target
help:
	@echo "Blockchain Analytics Pipeline"
	@echo ""
	@echo "Usage: make [target]"
	@echo ""
	@echo "Targets:"
	@echo "  install      Install dependencies"
	@echo "  dev          Install development dependencies"
	@echo "  test         Run tests"
	@echo "  lint         Run linting"
	@echo "  format       Format code"
	@echo "  clean        Clean build artifacts"
	@echo "  docker-build Build Docker images"
	@echo "  docker-up    Start all Docker services"
	@echo "  docker-down  Stop all Docker services"
	@echo "  api          Start API server (development)"
	@echo "  ui           Start UI (development)"

# =============================================================================
# Installation
# =============================================================================

install:
	pip install -r requirements.txt

dev:
	pip install -r requirements.txt
	pip install -e ".[dev]"
	pre-commit install

# =============================================================================
# Testing
# =============================================================================

test:
	pytest tests/ -v --cov=src --cov-report=term-missing

test-unit:
	pytest tests/unit/ -v

test-integration:
	pytest tests/integration/ -v

test-e2e:
	pytest tests/e2e/ -v

# =============================================================================
# Code Quality
# =============================================================================

lint:
	ruff check src/ tests/
	mypy src/

format:
	black src/ tests/
	isort src/ tests/
	ruff check --fix src/ tests/

# =============================================================================
# Development
# =============================================================================

api:
	uvicorn src.api.main:app --reload --host 0.0.0.0 --port 8000

ui:
	cd ui && npm run dev

cli:
	python -m src.cli

# =============================================================================
# Docker
# =============================================================================

docker-build:
	docker-compose build

docker-up:
	docker-compose up -d

docker-down:
	docker-compose down

docker-logs:
	docker-compose logs -f

docker-restart: docker-down docker-up

# =============================================================================
# Database
# =============================================================================

db-migrate:
	alembic upgrade head

db-rollback:
	alembic downgrade -1

db-reset:
	docker-compose exec postgres psql -U postgres -c "DROP DATABASE IF EXISTS blockchain_analytics;"
	docker-compose exec postgres psql -U postgres -c "CREATE DATABASE blockchain_analytics;"
	docker-compose exec postgres psql -U postgres -d blockchain_analytics -f /docker-entrypoint-initdb.d/init.sql

# =============================================================================
# ML Models
# =============================================================================

train-models:
	python -m src.cli train --model all

# =============================================================================
# Cleaning
# =============================================================================

clean:
	rm -rf build/
	rm -rf dist/
	rm -rf *.egg-info/
	rm -rf .pytest_cache/
	rm -rf .mypy_cache/
	rm -rf .ruff_cache/
	rm -rf htmlcov/
	rm -rf .coverage
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete

clean-docker:
	docker-compose down -v
	docker system prune -f

# =============================================================================
# Quick Start
# =============================================================================

quickstart: docker-up
	@echo ""
	@echo "Blockchain Analytics Pipeline is starting..."
	@echo ""
	@echo "Services:"
	@echo "  API:      http://localhost:8000"
	@echo "  Docs:     http://localhost:8000/docs"
	@echo "  UI:       http://localhost:3000"
	@echo "  Grafana:  http://localhost:3001"
	@echo ""
