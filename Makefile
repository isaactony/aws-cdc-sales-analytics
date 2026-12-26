.DEFAULT_GOAL := help
.PHONY: leftovers check-screenshots aws-tables aws-start aws-dbt aws-live aws-reconcile aws-trace aws-reliability aws-latency aws-dashboard lambda tf-check tf-security base-plan base-apply base-destroy pipeline-plan pipeline-apply pipeline-destroy help setup up down backfill live load sync dbt dbt-docs local reconcile score sql-check dashboard report screenshots test test-unit test-dashboard test-integration lint format secrets

# Shop history ends today, so live orders follow on without a gap
TODAY = $(shell TZ=Africa/Nairobi date +%F)

help: ## Show this list
	@grep -hE '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-18s %s\n", $$1, $$2}'

setup: ## Install Python packages
	uv sync

up: ## Start local Postgres
	docker compose up -d --wait

down: ## Stop local Postgres and keep its data
	docker compose down

backfill: up ## Replace the shop with 18 months of history (make backfill AS_OF=2027-01-31)
	uv run python -m generator backfill $(if $(AS_OF),--as-of $(AS_OF))

live: up ## Run 300 live transactions, about a minute (make live EVENTS=1000 RATE=10)
	uv run python -m generator live --events $(or $(EVENTS),300) --rate $(or $(RATE),5)

load: up ## Copy the whole shop into local bronze tables
	uv run python -m cdc_simulator load

sync: up ## Bring in every change since the last load or sync
	uv run python -m cdc_simulator sync

dbt: ## Build and test every model
	uv run dbt build --project-dir dbt --profiles-dir dbt

dbt-docs: ## Write the dbt documentation and lineage to dbt/target
	uv run dbt docs generate --project-dir dbt --profiles-dir dbt

local: ## The whole local pipeline, start to finish
	$(MAKE) backfill AS_OF=$(TODAY)
	$(MAKE) load
	$(MAKE) dbt
	$(MAKE) live sync
	$(MAKE) dbt
	$(MAKE) reconcile score

reconcile: ## Compare every row in Postgres with the warehouse
	uv run python -m scripts.reconcile

score: ## Mark the anomaly detector against the planted anomalies
	uv run python -m scripts.score_anomalies

dashboard: ## Open the dashboard on http://localhost:8501
	uv run streamlit run dashboard/app.py

report: ## Write docs/analytics-report.md and its charts from the warehouse
	uv run --group screenshots python -m analytics.report

screenshots: dbt-docs ## Capture every dashboard page and the lineage with your Chrome
	uv run --group screenshots python -m scripts.capture_dashboard

check-screenshots: ## List the screenshots still missing
	uv run python -m scripts.check_screenshots

sql-check: ## Compile the models for Athena and check the SQL, without an AWS account
	uv run --group aws python -m scripts.check_athena_sql

test: test-unit test-dashboard test-integration ## Run every test

test-unit: ## Tests that need nothing running
	uv run pytest tests/unit

test-dashboard: ## Check every page's numbers against separate SQL
	uv run pytest tests/dashboard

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

# ---- AWS. Every plan is saved, and apply runs only that saved plan. ----
TF_BASE := terraform -chdir=terraform/base
TF_PIPELINE := terraform -chdir=terraform/pipeline
MY_IP = $(shell curl -4 -s --max-time 10 https://checkip.amazonaws.com)

lambda: ## Zip the Lambda into build/
	uv run python -m scripts.build_lambda

tf-check: lambda ## Format, validate and test the Terraform, without an AWS account
	terraform fmt -check -recursive terraform
	for layer in base pipeline; do \
	  terraform -chdir=terraform/$$layer init -backend=false -input=false >/dev/null && \
	  terraform -chdir=terraform/$$layer validate && \
	  terraform -chdir=terraform/$$layer test || exit 1; \
	done

tf-security: ## Scan the Terraform for security problems
	uvx --python 3.12 checkov==3.4.17 --config-file .checkov.yml

base-plan: ## Plan the layer that costs almost nothing (budget, S3, Glue, Athena, alerts)
	$(TF_BASE) init -input=false >/dev/null
	$(TF_BASE) plan -out=tfplan

base-apply: ## Apply the saved base plan
	$(TF_BASE) apply tfplan

base-destroy: ## Plan the removal of the base layer. Then run base-apply
	$(TF_BASE) plan -destroy -out=tfplan

pipeline-plan: lambda ## Plan the layer billed by the hour (RDS, DMS, Kinesis, Lambda, Firehose)
	$(TF_PIPELINE) init -input=false >/dev/null
	@TF_VAR_my_ip=$(MY_IP) $(TF_PIPELINE) plan -out=tfplan

pipeline-apply: ## Apply the saved pipeline plan
	$(TF_PIPELINE) apply tfplan

pipeline-destroy: ## Plan the removal of the pipeline layer. Then run pipeline-apply
	@TF_VAR_my_ip=$(MY_IP) $(TF_PIPELINE) plan -destroy -out=tfplan

CLOUD := uv run --group aws python -m cloud

aws-tables: ## Create the bronze tables in Athena
	$(CLOUD) tables

aws-start: ## Fill RDS, create the DMS user, start DMS and wait for the full load
	$(CLOUD) run -m generator backfill --replace-remote --as-of $(or $(AS_OF),$(TODAY))
	$(CLOUD) reader
	$(CLOUD) start
	$(CLOUD) load

aws-live: ## Run 300 live transactions on RDS
	$(CLOUD) run -m generator live --events $(or $(EVENTS),300) --rate $(or $(RATE),5)

aws-dbt: ## Build and test every model on Athena
	$(CLOUD) dbt build

aws-reconcile: ## Compare every row in RDS with Athena. Stop writing first
	$(CLOUD) reconcile

aws-trace: ## Follow one update and one delete through every hop
	$(CLOUD) trace

aws-reliability: ## Break the pipeline six ways and check the result
	$(CLOUD) reliability

aws-latency: ## Time 240 marked commits to bronze and to gold
	$(CLOUD) latency

aws-dashboard: ## Open the dashboard on Athena data
	$(CLOUD) run -m streamlit run dashboard/app.py

leftovers: ## Ask AWS whether anything from this project is still there
	@scripts/leftovers.sh
