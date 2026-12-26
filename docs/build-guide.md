# Build guide

## Phase 1: the source

| Decision | Why |
|---|---|
| One fixed seed and one fixed end date | Anybody who runs it gets the same rows, so results can be checked |
| The backfill reads the database back and compares checksums | Proves the load changed nothing |
| `REPLICA IDENTITY FULL` on every table | Postgres logs only the key of a deleted row by default. We need the amounts too. The price is a bigger change log |
| Local Postgres runs with `wal_level=logical` | A test can read the change log with `test_decoding`, the plugin planned for DMS |
| A cap on how much log a replication slot can hold | A forgotten slot would otherwise fill the disk. A slot that passes the cap is lost and needs a new full load |
| Tests use their own `shop_test` database | Running tests never touches the shop you are working with |
| Backfill refuses a database that isn't local unless told to | It drops the schema first |

## Phase 2: the warehouse, on a laptop

| AWS | Laptop stand-in |
|---|---|
| DMS | `cdc_simulator/capture.py`: a full load, then real changes read from a Postgres replication slot, written as DMS JSON |
| Kinesis and Firehose | `cdc_simulator/warehouse.py`: numbers the records and appends them |
| Lambda | `transform/bronze.py`, the same file on both sides |
| Iceberg on S3, Athena | DuckDB, with the same dbt models |

| Decision | Why |
|---|---|
| One bronze shape for all tables, with the row kept as JSON | A new source column lands without a schema change |
| Order by commit time, log position, record number, then sequence | Commit times tie inside a transaction. [More here](decisions/0001-silver-layer.md) |
| All differences between DuckDB and Athena sit in `dbt/macros/portable.sql` | The models stay the same on both |
| Tests that check results, not only columns | Revenue, order totals and payments must agree across tables |
| The anomaly detector sees only earlier days | It would work the same way live |
| Names, emails and phone numbers stop at silver | Gold doesn't need them |

`make sql-check` compiles the models for Athena and parses the SQL without an AWS account. It proves the syntax, not the results. Real Athena results come in phase 5.

The DMS message format here follows the AWS docs. Phase 5 starts by comparing it with real DMS records.

### How the anomaly detector scored (local)

It finds all 7 planted sales, refund and payment anomalies, with no false alarms. Read that with care.

- The score is for the fixed history alone. When live orders began two days after the history ended, the empty day between was flagged too. That is a fair catch, but it counts as a false alarm here. A different end date gives different days, so the score can change.
- The first version counted payment failures, so every busy day looked like an outage, and it also flagged unusually *few* refunds. It raised 5 false alarms. Using the failure rate, and only high values, removed them. That fix came after seeing the results on this same data, so the score is not a fair test on new data.
- Black Friday is excluded by the calendar. Without that it would be flagged both years.
- It does not look for the price glitch or the Mombasa delivery week. Those are 2 of the 9 planted anomalies.

## Phase 3: the dashboard, on local data

| Decision | Why |
|---|---|
| Each page loads small summaries once and filters them in memory | Athena charges for at least 10 MB on every query. Moving a filter costs nothing and is instant |
| Summaries are cached for ten minutes | Several people looking at a page start one set of queries |
| Periods are whole weeks: 7, 28, 91 and 364 days | Shops have a weekly rhythm. The period before then holds the same weekdays, so the comparison is fair |
| Today is left out | A half-finished day looks like a crash |
| Long periods show whole weeks only | A part week at either end would look like a drop |
| Every page says "Local data" | A laptop result can't be mistaken for an AWS one |
| Page numbers are tested against separate SQL on silver | A test that reads the same tables as the page would repeat the page's mistakes |
| DuckDB is opened and closed for each query | An open connection would stop dbt from writing |

`make dashboard` opens it. `make report` rebuilds the [analytics report](analytics-report.md), and `make screenshots` captures every page with your own Chrome.

## Phase 4: Terraform for AWS

The reasons are in [decision 0002](decisions/0002-aws-layout.md). No account is needed for these two:

- `make tf-check` formats, validates and tests both layers against a pretend AWS.
- `make tf-security` scans them for security problems.

To build the base layer, copy `terraform/base/terraform.tfvars.example` to `terraform.tfvars`, put your email in it, and set up an AWS CLI profile called `cdc` that is **not** the root user. Then run `make base-plan`, read it, and run `make base-apply`. AWS emails you a link that you must click before alerts arrive.

**AWS result, 26 December 2026.** The base layer applied cleanly with 14 resources added. Read back from AWS afterwards:

- The bucket blocks all public access, encrypts files and refuses connections without TLS.
- The four Glue databases exist.
- A test query ran in the Athena workgroup, which enforces the 500 MB limit.
- The alert email is confirmed.
- A second plan found no changes.

### What it costs (estimates, us-east-1)

| While the pipeline layer exists | Per hour |
|---|---|
| RDS `db.t4g.micro` and 20 GB disk | $0.019 |
| DMS `dms.t3.small` and 20 GB disk | $0.040 |
| Kinesis, one shard | $0.015 |
| Two public addresses | $0.010 |
| Alarms and two secrets | $0.002 |
| **Total** | **about $0.09** |

Data, queries and logs should add about $0.50 to a three-hour session. The real bill goes here in phase 8.

Guards: budget emails at $3, $5 and $8, a 500 MB limit on every Athena query, and an email every three hours while the pipeline layer is up. The budget counts the whole AWS account, and its figures arrive hours late.

## Phases 5 to 7: the run on AWS

![Eight tables loaded by DMS](images/19-dms-task.png)

| Step | Command |
|---|---|
| Plan and build the hourly layer | `make pipeline-plan`, read it, `make pipeline-apply` |
| Create the bronze tables | `make aws-tables` |
| Fill RDS, start DMS and wait for the full load | `make aws-start` |
| Build and test the models | `make aws-dbt` |
| Make live changes, then compare every row | `make aws-live`, `make aws-reconcile` |
| Follow one update and one delete | `make aws-trace` |
| Break it on purpose | `make aws-reliability` |
| Time it | `make aws-latency` |

**AWS results, 26 December 2026.** The raw files are in [results/aws](../results/aws).

- The full load carried 308,294 rows in 290 seconds.
- One price change went from 450 to 460 and shows as two versions in the product history. One deleted customer is marked as deleted in silver.
- All 8 tables matched Postgres row by row, twice.
- 5 of 6 failure tests passed. DMS dropped the values of a column added while it ran.
- Latency was measured on 240 commits, one a second. The method is written in `latency.json`.

![Records through Kinesis](images/20-kinesis.png)

What the real run changed in the code is in [decision 0002](decisions/0002-aws-layout.md).

## Phase 8: taking it down

The steps are in the [runbook](runbook.md#take-it-down).

**AWS result, 26 December 2026.** All 54 resources in the hourly layer were destroyed. Asked directly, AWS lists no database, DMS instance, stream, Firehose, Lambda, secret, alarm or network from the project.

![54 resources destroyed](images/33-pipeline-removed.png)
