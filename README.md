# Near real-time sales analytics on AWS with change data capture

Every sale in a Postgres shop flows through AWS DMS, Kinesis and Firehose into Iceberg tables, then through dbt into a dashboard. The shop and its customers are invented.

**Status:** Phase 2 of 8. The source, change capture and warehouse run on a laptop. Nothing has been built on AWS yet.

## Run it

You need Docker, [uv](https://docs.astral.sh/uv/) and make. No AWS account.

```bash
make setup
make local
make test
```

`make local` replaces the local shop with 18 months of history, loads it into DuckDB, builds the models, makes a minute of live changes, brings those in, and checks every row against Postgres. `make help` lists the single steps.

## Docs

- [Data dictionary](docs/data-dictionary.md)
- [Build guide](docs/build-guide.md)
- [Screenshots](docs/SCREENSHOTS.md)
- [Why silver works the way it does](docs/decisions/0001-silver-layer.md)
