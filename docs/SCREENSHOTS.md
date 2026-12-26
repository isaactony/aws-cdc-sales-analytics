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
| 06 | `06-dbt-lineage.png` | Captured by `make screenshots` | The full lineage graph | Nothing | From change events to dashboard tables |
| 07 | `07-dashboard-overview.png` | Captured by `make screenshots` | Revenue, orders, refunds and payment failures against the period before | Nothing | The shop at a glance |
| 08 | `08-dashboard-sales.png` | Captured by `make screenshots` | Order trends and the hour by weekday grid | Nothing | When and what people buy |
| 09 | `09-dashboard-customers.png` | Captured by `make screenshots` | Cohort grid and customer segments | Nothing | Who comes back, and who has gone quiet |
| 10 | `10-dashboard-products.png` | Captured by `make screenshots` | Profit by category and the stock table | Nothing | What earns money and what is running out |
| 11 | `11-dashboard-payments.png` | Captured by `make screenshots` | Failure rates, the what-if slider and late deliveries | Nothing | Where orders are lost after the click |
| 12 | `12-dashboard-health.png` | Captured by `make screenshots` | Freshness, changes received, delay and the match with Postgres | Nothing | Can we trust these numbers? |
| 13 | `13-terraform-tests.png` | Terminal, after `make tf-check` | Both layers passing | Username and path in the prompt | The infrastructure is tested before it exists |
| 14 | `14-base-plan.png` | Terminal, after `terraform -chdir=terraform/base show tfplan`, which shows the saved plan again | The last lines, with "14 to add" | Username, path, email and account ID | Reading the plan before anything is built |
| 15 | `15-base-apply.png` | Terminal, after `terraform -chdir=terraform/base state list` | The 14 `aws_` resources | Username and path in the prompt | The base layer is up |
| 16 | `16-budget-alert.png` | AWS Console, **Billing and Cost Management**, **Budgets**, `shop-project-limit` | The $10 limit and the four alerts | Account ID, email and any other budgets | The spending limit came first |

Later phases add their own rows.
