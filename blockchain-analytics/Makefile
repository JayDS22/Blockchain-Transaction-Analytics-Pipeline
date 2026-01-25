.PHONY: help install test lint docker-up docker-down api

help:
	@echo "Blockchain Analytics Pipeline"
	@echo ""
	@echo "  install      Install dependencies"
	@echo "  test         Run tests"
	@echo "  lint         Run linting"
	@echo "  docker-up    Start Docker services"
	@echo "  docker-down  Stop Docker services"
	@echo "  api          Start API server (dev)"

install:
	pip install -r requirements.txt

test:
	pytest tests/ -v --cov=src

lint:
	ruff check src/ tests/

docker-up:
	docker compose up -d

docker-down:
	docker compose down

api:
	uvicorn src.api.main:app --reload --host 0.0.0.0 --port 8000

quickstart: docker-up
	@echo ""
	@echo "Services running:"
	@echo "  API:     http://localhost:8000"
	@echo "  Docs:    http://localhost:8000/docs"
	@echo "  UI:      http://localhost:3000"
	@echo "  Grafana: http://localhost:3001"
