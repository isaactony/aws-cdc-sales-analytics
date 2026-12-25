# Near real-time sales analytics on AWS with change data capture

Every sale in a Postgres shop flows through AWS DMS, Kinesis and Firehose into Iceberg tables, then through dbt into a dashboard. The shop and its customers are invented.

**Status:** Phase 1 of 8. The source database and data generator work locally. Nothing has been built on AWS yet.

## Run it

You need Docker, [uv](https://docs.astral.sh/uv/) and make. No AWS account.

```bash
make setup
make backfill
make live
make test
```

`make backfill` replaces the local shop with 18 months of history. `make live` then adds about a minute of inserts, updates and deletes. `make help` lists the rest.

## Docs

- [Data dictionary](docs/data-dictionary.md)
- [Build guide](docs/build-guide.md)
- [Screenshots](docs/SCREENSHOTS.md)
