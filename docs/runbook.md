# Runbook

Run everything from the project folder. The AWS commands use the CLI profile `cdc`.

## Is it healthy?

1. Open the dashboard's **Pipeline health** page (`make aws-dashboard`).
2. Run `make aws-reconcile`. It must end with "Everything matches". Stop writing to the shop first, because rows still on their way count as differences.

## When an alarm fires

| Alarm | What it means | What to do |
|---|---|---|
| `shop-failed-records` | The Lambda refused a record | Read the record and its reason under `errors/` in the bucket. Fix the cause, then send the row again by updating it in Postgres |
| `shop-failed-delivery` | Firehose could not write to Iceberg | Read the Firehose log group. Check that the bronze table exists and the Firehose role can write to it |
| `shop-transform-errors` | The Lambda itself crashed | Read its log group. Firehose tries again by itself |
| `shop-firehose-behind` | Firehose is falling behind the stream | Look for Lambda errors first, then for more records than one shard can take |
| `shop-dms-behind` | DMS is behind Postgres | Look at the task status and its log. Resume it if it stopped |
| `shop-slot-growing`, `shop-log-on-disk` | Postgres is keeping log that DMS hasn't read | Start DMS again soon. If DMS is not coming back, drop the replication slot or the disk fills |

## Common jobs

**Restart DMS.** Stop the task, then choose **Resume**, not **Restart**. Resume carries on from the last position. Restart copies every row again.

**Add a column to a source table.** DMS dropped a new column's values in our test, and a resume didn't fix it.

1. Add the column in Postgres.
2. Run a new full load. We expect this to pick the column up but haven't tested it.
3. Check that the value shows in the bronze `payload` before you use it.
4. Add the column to `dbt/macros/source_tables.sql` and the models.

**The replication slot was lost.** Changes are missing for good, so start again. Empty the bronze tables, run a new full load, then rebuild with `python -m cloud dbt build --full-refresh`. Without the full refresh, old history stays and overlaps the new.

**Your IP address changed.** Run `make pipeline-plan`. It should change one firewall rule. Then run `make pipeline-apply`.

## Take it down

1. `make check-screenshots`
2. `make pipeline-destroy`, read the plan, then `make pipeline-apply`. This stops everything billed by the hour.
3. `make base-destroy`, read the plan, then `make base-apply`. **This deletes the data in the bucket for good.**
4. Delete the log group `dms-tasks-shop-dms`. DMS makes it by itself, so Terraform doesn't know about it.
5. `make leftovers` must end with "Nothing is left".
