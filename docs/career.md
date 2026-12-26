# CV bullets and a LinkedIn post

## CV bullets

- Built a change data capture pipeline on AWS (RDS, DMS, Kinesis, Lambda, Firehose, Iceberg, Athena, dbt) that delivered 95% of database commits to the data lake within 85 seconds, and matched the source row by row across 8 tables and 308,000 rows.
- Tested the pipeline against six failure cases, including duplicates, late records and restarts. Five passed. Found that DMS, with table change tracking off, silently drops newly added columns, and wrote the procedure for handling it.
- Defined all 68 AWS resources in Terraform, with hourly-billed parts kept separate from storage, spending alerts, and an estimated running cost of $0.09 an hour.

## LinkedIn post

I built a sales pipeline on AWS and then tried to break it.

Every sale in a Postgres database flows through DMS, Kinesis and Firehose into Iceberg tables, then through dbt into a dashboard. The shop is invented, but the pipeline really ran.

In my test, 95% of changes reached the data lake within 85 seconds. The dashboard tables took about five minutes. When I stopped the writes and compared the two sides, every row matched.

Then came the failure tests. Duplicates, late records, deletes, broken records and a restart all passed.

One test failed. I added a column to a table while everything was running, and DMS dropped its values without a single error. The row arrived looking fine. If I hadn't checked, I would have found out from a wrong report months later.

That failure taught me more than the five that passed. It is in the README, next to the results.
