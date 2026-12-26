# Near real-time sales analytics on AWS with change data capture

Every sale in a Postgres shop flows through AWS DMS, Kinesis and Firehose into Iceberg tables, then through dbt into a dashboard. The shop and its customers are invented.

**Status:** Phase 4 of 8. The source, change capture, warehouse and dashboard run on a laptop. On AWS, the base layer is up (budget, storage, catalog, query limits and alerts). The pipeline that moves the data there has not been built yet.

## Run it

You need Docker, [uv](https://docs.astral.sh/uv/) and make. No AWS account.

```bash
make setup
make local
make dashboard
```

`make local` replaces the local shop with 18 months of history, loads it into DuckDB, builds the models, makes a minute of live changes, brings those in, and checks every row against Postgres. `make dashboard` then opens the pages on http://localhost:8501. `make test` runs every test, and `make help` lists the single steps.

## Docs

- [Analytics report](docs/analytics-report.md): nine questions, their answers and the SQL
- [Data dictionary](docs/data-dictionary.md)
- [Build guide](docs/build-guide.md)
- [Screenshots](docs/SCREENSHOTS.md)
- [Why silver works the way it does](docs/decisions/0001-silver-layer.md)
