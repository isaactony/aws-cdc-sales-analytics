# Near real-time sales analytics on AWS with change data capture

[![CI](https://github.com/isaactony/aws-cdc-sales-analytics/actions/workflows/ci.yml/badge.svg)](https://github.com/isaactony/aws-cdc-sales-analytics/actions/workflows/ci.yml)

Every sale in a Postgres shop flows through AWS DMS, Kinesis and Firehose into Iceberg tables, then through dbt into a dashboard. It ran on AWS on 26 December 2026 and was measured there. Everything billed by the hour was then removed. The same models and dashboard run on a laptop, with no AWS account. The shop and its customers are invented.

![The dashboard pages, reading from Athena](docs/images/demo.gif)

## The problem

A shop wants to know how today is going, but its sales sit in the database that takes the orders. Heavy reports slow that database down. A nightly export is a day late, and it misses rows that changed twice or were deleted in between.

Change data capture reads the database's own change log instead. Every insert, update and delete arrives once it is committed, with little extra work for the shop.

## How it works

![How a sale travels from Postgres to the dashboard](docs/images/architecture.svg)

On a laptop, Docker Postgres and a small DMS stand-in feed DuckDB. The Lambda code, the dbt models and the dashboard are the same files.

## Results on AWS

Every number comes from a file in [results/aws](results/aws).

| Question | Measured |
|---|---|
| Did the full load arrive? | 308,294 rows, the same count in Postgres, DMS and bronze |
| Does the warehouse match the shop? | All 8 tables match row by row after live changes, and revenue agrees to the cent |
| How long from commit to bronze? | Half within 61 seconds, 95% within 85 seconds (240 commits) |
| How long from commit to gold? | Half within 3 min 53 s, 95% within 5 min 8 s, with dbt running back to back |
| What does it survive? | 5 of 6 failure tests passed |

**The test that failed.** I added a column to a Postgres table while the pipeline ran. The row arrived, but DMS dropped the new column without an error, and stopping and resuming the task didn't bring it back. A full reload should, but I haven't tested that. I had left DMS's option for tracking table changes off, because it needs more database rights, so turning it on may also help. Until then, a new column needs a planned step in the [runbook](docs/runbook.md).

The other five were duplicate records, records out of order, deletes, broken records and a pipeline restart.

| | |
|---|---|
| ![DMS table statistics](docs/images/19-dms-task.png) | ![The alarm that fired](docs/images/26-failure-alert.png) |
| Full load done, live changes arriving | Broken records set off the alarm |
| ![Athena query](docs/images/25-athena-query.png) | ![Pipeline health page](docs/images/health-top.png) |
| Daily sales from the gold layer | The health page, reading from Athena |

[All the screenshots](docs/SCREENSHOTS.md). The charts drop to zero on 25 December because the invented history ended the day before and the live orders started the day after. `make local` no longer leaves that gap.

## Run it on your laptop

You need Docker, [uv](https://docs.astral.sh/uv/) and make.

```bash
make setup
make local
make dashboard
```

`make local` builds 18 months of shop history up to today, loads it, builds the models, makes a minute of live changes, brings those in, and checks every row against Postgres. `make dashboard` then opens http://localhost:8501. `make test` runs every test and `make help` lists the rest.

To run it on AWS, follow the [build guide](docs/build-guide.md#phases-5-to-7-the-run-on-aws).

## Cost

The parts billed by the hour come to about $0.09 an hour, so a three-hour session is estimated at under $1. That is an estimate from AWS prices, not a bill. The Terraform is split in two, so the hourly parts can be removed while the data stays.

## Trade-offs

| Choice | What it costs |
|---|---|
| Firehose waits up to 60 seconds before writing | Nothing reaches bronze faster than that, but there are far fewer small files |
| Silver is rebuilt by dbt on a schedule | Gold is minutes behind, not seconds |
| RDS and DMS have public addresses, closed to everything but my laptop and each other | It avoids paying for a NAT gateway. In production they would be private |
| One Kinesis shard and one zone | Cheap, but no spare capacity |

## What I learned

- DMS writes its log position in a format I hadn't expected, so my first parser returned nothing. The local stand-in now copies the real format.
- Athena's usual time parser cuts microseconds to milliseconds. That was enough to make 55,967 orders differ in a rehearsal.
- A second full load on top of old history made product versions overlap. A new load now clears the derived tables first.

## Docs

- [Case study](docs/case-study.md): the whole story, including the test that failed
- [Build guide](docs/build-guide.md) and [runbook](docs/runbook.md)
- [Analytics report](docs/analytics-report.md): nine questions, their answers and the SQL, on local data
- [Data dictionary](docs/data-dictionary.md)
- Decisions: [the silver layer](docs/decisions/0001-silver-layer.md) and [the AWS layout](docs/decisions/0002-aws-layout.md)
