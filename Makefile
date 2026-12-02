# Single entry point for local development and CI.
SHELL := /bin/bash
.DEFAULT_GOAL := help

-include .env
export

BACKEND_DIR  := backend
FRONTEND_DIR := frontend
BACKEND_HOST ?= 127.0.0.1
BACKEND_PORT ?= 8000
FRONTEND_PORT ?= 4321
API_PROXY_TARGET ?= http://$(BACKEND_HOST):$(BACKEND_PORT)

UV   := uv --directory $(BACKEND_DIR)
PNPM := pnpm --dir $(FRONTEND_DIR)
COMPOSE := docker compose

.PHONY: help
help: ## Show available targets
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

# --- Setup -------------------------------------------------------------------

.PHONY: install install-backend install-frontend
install: install-backend install-frontend ## Install backend (.venv via uv) and frontend (pnpm) dependencies
	@if [ -d .git ]; then $(UV) run pre-commit install --config ../.pre-commit-config.yaml >/dev/null && echo "pre-commit hooks installed"; fi

install-backend:
	$(UV) sync --locked

install-frontend:
	$(PNPM) install --frozen-lockfile

.PHONY: e2e-install
e2e-install: ## Install Playwright browsers (chromium)
	$(PNPM) exec playwright install chromium

# --- Run ---------------------------------------------------------------------

.PHONY: start stop free-ports dev-backend dev-frontend
start: install free-ports $(LOCAL_DB_UP) db-migrate ## Run backend and frontend with hot reload (local DB only if APP_DATABASE_URL is local/unset)
	@echo "Backend:  http://$(BACKEND_HOST):$(BACKEND_PORT)/api/docs"
	@echo "Frontend: http://localhost:$(FRONTEND_PORT)"
	@$(MAKE) --no-print-directory -j2 dev-backend dev-frontend

stop: free-ports ## Stop whatever is listening on the backend/frontend ports

# Kills any previous instance on our ports so we never end up with duplicates on other ports.
free-ports:
	@for port in $(BACKEND_PORT) $(FRONTEND_PORT); do \
		pids=$$(lsof -ti tcp:$$port -sTCP:LISTEN 2>/dev/null); \
		if [ -n "$$pids" ]; then \
			echo "Port $$port busy (pid $$(echo $$pids | tr '\n' ' ')), stopping it..."; \
			kill $$pids 2>/dev/null; \
			for _ in 1 2 3 4 5 6 7 8 9 10; do lsof -ti tcp:$$port -sTCP:LISTEN >/dev/null 2>&1 || break; sleep 0.5; done; \
			pids=$$(lsof -ti tcp:$$port -sTCP:LISTEN 2>/dev/null); \
			if [ -n "$$pids" ]; then kill -9 $$pids 2>/dev/null; fi; \
		fi; \
	done

dev-backend:
	$(UV) run uvicorn msf_timeline_news.bootstrap:create_app --factory --reload \
		--host $(BACKEND_HOST) --port $(BACKEND_PORT)

# --ignore-lock keeps astro in the foreground even when it detects an AI agent (it would
# otherwise auto-background and make would lose track of the process).
dev-frontend:
	$(PNPM) exec astro dev --ignore-lock --port $(FRONTEND_PORT)

# --- Database (PostgreSQL in Docker Compose, host port $(POSTGRES_PORT)) -------

POSTGRES_PORT ?= 5433
POSTGRES_USER ?= msf
POSTGRES_DB ?= msf_timeline_news

# The app uses APP_DATABASE_URL (e.g. Supabase) when set; the local compose DB is only
# started when that URL is unset or points to this machine.
LOCAL_DATABASE_URL := postgresql+asyncpg://msf:msf@127.0.0.1:$(POSTGRES_PORT)/$(POSTGRES_DB)
LOCAL_DB_UP := $(if $(APP_DATABASE_URL),$(if $(findstring @127.0.0.1:,$(APP_DATABASE_URL))$(findstring @localhost:,$(APP_DATABASE_URL)),db-up,),db-up)

.PHONY: db-up db-down db-migrate db-revision db-psql
db-up: ## Start PostgreSQL (docker compose) and wait until it is healthy
	$(COMPOSE) up -d --wait postgres

db-down: ## Stop PostgreSQL (data is kept in the compose volume)
	$(COMPOSE) stop postgres

db-migrate: ## Apply database migrations (alembic upgrade head)
	$(UV) run alembic upgrade head

db-revision: ## Autogenerate a migration from the schema: make db-revision m="add foo"
	@test -n "$(m)" || { echo 'usage: make db-revision m="message"'; exit 1; }
	$(UV) run alembic revision --autogenerate -m "$(m)"

db-psql: ## Open psql inside the database container
	$(COMPOSE) exec postgres psql -U $(POSTGRES_USER) -d $(POSTGRES_DB)

# --- Ingestion (msf.es via Cloudflare Browser Run; every step is resumable) ----

.PHONY: ingest-discover ingest-fetch ingest-import ingest-parse ingest-stats
# Ingestion always runs against the local DB: it holds the raw HTML (pages.html), which the
# hosted copy (Supabase) does not.
ingest-discover ingest-fetch ingest-import ingest-parse ingest-stats: export APP_DATABASE_URL := $(LOCAL_DATABASE_URL)
ingest-discover: db-up db-migrate ## Register every news URL from the msf.es sitemap as pending
	$(UV) run msf-ingest discover

ingest-fetch: db-up db-migrate ## Download pending pages, >=12 s apart: make ingest-fetch [LIMIT=100]
	$(UV) run msf-ingest fetch $(if $(LIMIT),--limit $(LIMIT))

DIR ?= noticias/html
ingest-import: db-up db-migrate ## Load pages already saved as DIR/<slug>.html: make ingest-import [DIR=noticias/html]
	$(UV) run msf-ingest import $(abspath $(DIR))

ingest-parse: db-up db-migrate ## Parse downloaded HTML into news (REPARSE=1 re-parses everything)
	$(UV) run msf-ingest parse $(if $(REPARSE),--reparse)

ingest-stats: db-up db-migrate ## Count pages per ingestion status
	$(UV) run msf-ingest stats

# --- Quality -----------------------------------------------------------------

.PHONY: lint lint-backend lint-frontend
lint: lint-backend lint-frontend ## Lint and check formatting (ruff, import-linter, eslint, prettier)

lint-backend:
	$(UV) run ruff check .
	$(UV) run ruff format --check .
	$(UV) run lint-imports

lint-frontend:
	$(PNPM) lint

.PHONY: format
format: ## Auto-format and auto-fix
	$(UV) run ruff format .
	$(UV) run ruff check --fix .
	$(PNPM) format

.PHONY: typecheck typecheck-backend typecheck-frontend
typecheck: typecheck-backend typecheck-frontend ## Static type checks (mypy --strict, astro check)

typecheck-backend:
	$(UV) run mypy

typecheck-frontend:
	$(PNPM) typecheck

# --- Tests -------------------------------------------------------------------

.PHONY: test test-backend test-frontend test-e2e
test: test-backend test-frontend test-e2e ## Run all tests (pytest, vitest, playwright)

test-backend:
	$(UV) run pytest --cov --cov-report=term --cov-report=xml

test-frontend:
	$(PNPM) test

test-e2e:
	$(PNPM) test:e2e

# --- Build -------------------------------------------------------------------

.PHONY: build build-backend build-frontend
build: build-backend build-frontend ## Build backend wheel and frontend static site

build-backend:
	$(UV) build

build-frontend:
	$(PNPM) build

.PHONY: api-types
api-types: ## Regenerate frontend API types from the backend OpenAPI schema
	$(UV) run python -c "import json; from msf_timeline_news.bootstrap import create_app; print(json.dumps(create_app().openapi(), indent=2))" > $(FRONTEND_DIR)/src/lib/api/openapi.json
	$(PNPM) api:types

.PHONY: paper-assets
paper-assets: ## Regenerate the embedded assets of the MSF Times front page (fonts, texture, maps)
	pnpm --dir tools/paper-assets install --frozen-lockfile
	pnpm --dir tools/paper-assets build

PAPER_BASE_URL ?= http://$(BACKEND_HOST):$(BACKEND_PORT)
.PHONY: paper-pdfs
paper-pdfs: ## Print msf-times-pdf/<sepia|blanco>/msf-times-MM-DD.pdf for 366 days (needs backend up): [PAPER=white] [YEAR=] [FORCE=1] [ONLY=MM-DD]
	@PAPER="$(PAPER)" YEAR="$(YEAR)" LEAP="$(LEAP)" FORCE="$(FORCE)" ONLY="$(ONLY)" PAPER_BASE_URL="$(PAPER_BASE_URL)" \
		node tools/paper-pdfs/generate.mjs

.PHONY: paper-pdfs-upload
paper-pdfs-upload: ## Upload msf-times-pdf/{sepia,blanco} to S3 (AWS_* in .env): [PAPER=sepia|blanco] [FORCE=1] [DRY_RUN=1]
	uv run tools/paper-pdfs/upload.py $(if $(PAPER),--paper $(PAPER)) $(if $(FORCE),--force) $(if $(DRY_RUN),--dry-run)

.PHONY: clean
clean: ## Remove build artifacts and caches
	rm -rf $(BACKEND_DIR)/dist $(BACKEND_DIR)/.pytest_cache $(BACKEND_DIR)/.mypy_cache $(BACKEND_DIR)/.ruff_cache $(BACKEND_DIR)/coverage.xml $(BACKEND_DIR)/.coverage
	rm -rf $(FRONTEND_DIR)/dist $(FRONTEND_DIR)/.astro $(FRONTEND_DIR)/playwright-report $(FRONTEND_DIR)/test-results
