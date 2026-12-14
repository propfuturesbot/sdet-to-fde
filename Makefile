# One-command course environment. `make help` lists the targets.
SHELL := /bin/bash
.DEFAULT_GOAL := help

COMPOSE ?= docker compose
HELIOS_URL ?= http://localhost:8000
UP_TIMEOUT ?= 120

.PHONY: help up down logs dev seed billing-pg test lint types check model faults clean

help: ## List the targets
	@grep -hE '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-11s %s\n", $$1, $$2}'

up: ## Start Helios, Postgres and Ollama in Docker and wait until Helios is healthy
	$(COMPOSE) up -d --build
	@echo "Waiting for $(HELIOS_URL)/health ..."
	@for i in $$(seq 1 $(UP_TIMEOUT)); do \
		if curl -fsS $(HELIOS_URL)/health >/dev/null 2>&1; then \
			echo "Helios is up: $(HELIOS_URL)  (console: $(HELIOS_URL)/console, help centre: $(HELIOS_URL)/help)"; \
			exit 0; \
		fi; \
		sleep 1; \
	done; \
	echo "Helios did not answer within $(UP_TIMEOUT)s. Run 'make logs' to see why."; exit 1

down: ## Stop the containers (data volumes are kept)
	$(COMPOSE) down

logs: ## Follow the container logs
	$(COMPOSE) logs -f --tail=100

dev: ## Run Helios locally with uv and auto-reload (no Docker)
	uv sync --all-packages
	uv run helios serve --reload

seed: ## Rewrite the seed data (in Docker if Helios runs there, else locally)
	@if $(COMPOSE) ps --status running --services 2>/dev/null | grep -qx helios; then \
		$(COMPOSE) exec helios helios seed && $(COMPOSE) restart helios && $(MAKE) --no-print-directory billing-pg; \
	else \
		uv run helios seed; \
	fi

billing-pg: ## Reload the billing database into Postgres from billing.db
	$(COMPOSE) run --rm helios-seed
	$(COMPOSE) run --rm billing-pg

test: ## Run the tests: every solution, then every starter (its seeded bugs must be caught)
	uv run pytest -q
	@if ls projects/p*/tests >/dev/null 2>&1; then uv run pytest -q projects --tree starter; fi

lint: ## Ruff lint and format check
	uv run ruff check .
	uv run ruff format --check .

types: ## Mypy on the Helios package
	uv run mypy --ignore-missing-imports helios/src

check: lint types test ## Lint, types and tests

model: ## Download the default local models into Ollama (about 2.8 GB, once)
	$(COMPOSE) up -d ollama
	$(COMPOSE) --profile models run --rm ollama-pull

faults: ## Show the fault switches on the running Helios
	@curl -fsS $(HELIOS_URL)/_admin/faults; echo

clean: ## Stop everything, delete the Docker volumes, the local seed data and the caches
	$(COMPOSE) --profile models down --volumes --remove-orphans
	rm -rf data/generated .pytest_cache .ruff_cache .mypy_cache
