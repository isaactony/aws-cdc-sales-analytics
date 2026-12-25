# Screenshots

Save each file in `docs/images/` under the exact name below. Take them at full window width, as PNG.

**Hide every time:** AWS account ID, email addresses, IP addresses, endpoints and your username.

| No. | File | Open | Must show | Hide | Caption |
|---|---|---|---|---|---|
| 01 | `01-backfill.png` | Terminal, after `make backfill` | Row counts, checksum line, planted anomalies line | Username and path in the prompt | 18 months of shop history, loaded and checked against the generator |
| 02 | `02-live-mode.png` | Terminal, after `make live` | The final table of inserts, updates and deletes | Username and path in the prompt | Live mode writing all three kinds of change |
| 03 | `03-phase1-tests.png` | Terminal, after `make test` | Both "passed" lines | Username and path in the prompt | Unit and database tests passing |
| 04 | `04-dbt-build.png` | Terminal, after `make dbt` | The last lines, with the count of passes and zero errors | Username and path in the prompt | Every model and test passing on a laptop |
| 05 | `05-reconcile-local.png` | Terminal, after `make reconcile` | The whole table and "Everything matches" | Username and path in the prompt | Every row in Postgres matches the warehouse |
| 06 | `06-dbt-lineage.png` | Captured by script in phase 3 | The full lineage graph | Nothing | From change events to dashboard tables |

Later phases add their own rows.
