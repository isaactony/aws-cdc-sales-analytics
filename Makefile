.DEFAULT_GOAL := help
.PHONY: help setup up down backfill live test test-unit test-integration lint format secrets

help: ## Show this list
	@grep -hE '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-18s %s\n", $$1, $$2}'

setup: ## Install Python packages
	uv sync

up: ## Start local Postgres
	docker compose up -d --wait

down: ## Stop local Postgres and keep its data
	docker compose down

backfill: up ## Replace the shop with 18 months of history
	uv run python -m generator backfill

live: up ## Run 300 live transactions, about a minute (make live EVENTS=1000 RATE=10)
	uv run python -m generator live --events $(or $(EVENTS),300) --rate $(or $(RATE),5)

test: test-unit test-integration ## Run every test

test-unit: ## Tests that need nothing running
	uv run pytest tests/unit

test-integration: up ## Tests against local Postgres, in their own database
	uv run pytest tests/integration

lint: secrets ## Check style and secrets
	uv run ruff check .
	uv run ruff format --check .

format: ## Fix style
	uv run ruff check --fix .
	uv run ruff format .

secrets: ## Look for keys, account IDs and public IPs
	uv run python scripts/check_secrets.py
