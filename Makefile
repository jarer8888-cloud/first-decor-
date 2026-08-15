.DEFAULT_GOAL := help
SHELL := /bin/bash

API := apps/api
WEB := apps/web

.PHONY: help up down logs migrate seed revision test test-pg api web build lint fmt clean

help: ## Show available targets
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) \
	  | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

up: ## Start the full stack (db, redis, minio, api, web)
	docker compose up --build

down: ## Stop the stack and remove volumes
	docker compose down -v

logs: ## Tail service logs
	docker compose logs -f

migrate: ## Apply database migrations
	cd $(API) && alembic upgrade head

seed: ## Seed reference data (idempotent)
	cd $(API) && python -m app.seed

revision: ## Autogenerate a migration: make revision m="add x"
	cd $(API) && alembic revision --autogenerate -m "$(m)"

test: ## Run API tests (SQLite, no server required)
	cd $(API) && pytest -q

test-pg: ## Run API tests against PostgreSQL
	cd $(API) && TEST_DATABASE_URL="postgresql+psycopg://customs:customs@127.0.0.1:5432/customs_test" pytest -q

api: ## Run the API locally
	cd $(API) && uvicorn app.main:app --reload --port 8000

web: ## Run the web app locally
	cd $(WEB) && API_INTERNAL_URL=http://127.0.0.1:8000 npm run dev

build: ## Build the web app (type-checks both locales)
	cd $(WEB) && npm run build

lint: ## Lint the API
	cd $(API) && ruff check app tests

fmt: ## Format the API
	cd $(API) && ruff format app tests

clean: ## Remove build and cache artefacts
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
	rm -rf $(API)/.pytest_cache $(WEB)/.next
