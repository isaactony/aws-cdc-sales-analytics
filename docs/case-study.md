# The column that vanished without an error

*Case study of a near real-time sales pipeline on AWS*

I added a column to a Postgres table while my pipeline was running. The next row went through DMS, Kinesis, Lambda and Firehose and landed in the data lake. Nothing failed, no alarm fired, and the row looked fine.

The new column wasn't in it.

I only found out because I had written a test that went looking for it. This is the story of the pipeline around that test, what it got right, and what I would change before trusting it with a real shop.

## The problem

Picture an online shop in Kenya with 14,000 customers and about 60,000 orders over 18 months. The owner wants to know how today is going. The orders live in Postgres, and that database is busy taking new ones.

Running big reports on it slows down checkout. Copying it every night means the numbers are always a day old. The nightly copy also misses things. If a price changes twice in one afternoon, you only see the second change. If a row is deleted, it is simply gone.

I invented the shop and its data. The pipeline is real, and it ran on AWS on 26 December 2026.

## What I built

Postgres already keeps a log of every change it makes. Change data capture reads that log, so the shop's own tables are left alone.

![How a sale travels from Postgres to the dashboard](images/architecture.svg)

DMS copies all the existing rows once, then follows the log. Kinesis carries the changes. A small Lambda checks each record and picks its table, and Firehose writes it to Iceberg tables on S3. From there dbt takes over on Athena.

Each layer has one job. Bronze keeps every change exactly as it arrived. Silver works out what is true now. Gold holds the tables the dashboard reads.

![DMS after loading all eight tables](images/19-dms-task.png)

## The decisions that mattered

**I kept each row as JSON in bronze.** All eight tables share one shape, so a new column can't break the load. The price is that dbt has to unpack the JSON later.

**I never trusted arrival order.** Records can come twice, and they can come late. Silver sorts each change by its commit time, then by its position in the Postgres log. An old change that turns up late can't overwrite a newer one.

**I built product history from the log.** The usual dbt snapshot looks at the table each time it runs, so it misses anything that changed in between. The log has every version. When I moved a price from 450 to 460, both versions were there, each with the dates it was valid.

**I split the infrastructure in two.** The parts billed by the hour sit in one Terraform layer, and the storage sits in another. I could remove the expensive half and still query the data.

**I made it run on a laptop first.** The same dbt models and the same Lambda code run on DuckDB with a stand-in for DMS. Most mistakes cost me nothing.

## Did it work?

| What I checked | Result on AWS |
|---|---|
| Full load | 308,294 rows, the same count in Postgres, DMS and bronze |
| Every row compared after live changes | All 8 tables match, and revenue agrees to the cent |
| Commit to bronze | Half within 61 seconds, 95% within 85 seconds |
| Commit to gold | Half within 3 min 53 s, 95% within 5 min 8 s |
| Failure tests | 5 of 6 passed |

The timings come from 240 commits, one a second, with dbt running back to back.

Most of the wait is by choice. Firehose holds records for up to 60 seconds so that it doesn't write thousands of tiny files, and each dbt run took about two minutes. So I call this near real-time. It is fine for a sales dashboard and too slow for blocking fraud.

![Pipeline health, read from Athena](images/health-top.png)

## Then I tried to break it

I sent 100 records a second time, and silver ignored the copies. I sent an old stock level after a newer one, and the newer one stayed. Deleted rows arrived with their full contents and were marked as deleted. I stopped DMS, wrote 185 changes while it was down, and it caught up when I resumed it.

I also sent three broken records. The Lambda set them aside in S3 with a reason for each, and the alarm went off.

![The alarm firing on broken records](images/26-failure-alert.png)

The sixth test was the new column. The row arrived and the column didn't. I stopped the task and resumed it, and the column was still missing. I had designed bronze so that a new column could never break anything, and that worked. It also meant that nothing complained when the value was lost further upstream. Even my row comparison passed afterwards, because it only checked the columns it knew about.

Part of this was my choice. DMS has an option to track table changes, but on Postgres it needs more rights than I wanted to give it, so I left it off. It may have saved the column. I haven't tested it.

A full reload should bring the column back, but I haven't tested that, so I won't claim it.

## What the real run taught me

The laptop version passed all its tests, and AWS still surprised me.

- **The log position looked different.** DMS writes it in a longer format than the one I had planned for, so my parser returned nothing. Without it, two changes in one transaction could end up in the wrong order. I fixed the parser and made the stand-in copy the real format.
- **Athena was rounding time.** Its usual function drops everything smaller than a millisecond. In a rehearsal that made 55,967 orders look different from the source. A second function keeps the full value.
- **Loading twice broke the history.** A second full load left old product versions behind, and they overlapped with the new ones. I found this on the laptop after the AWS run. A new load now clears the old tables first.

All three would have been easy to miss. In the rehearsal, revenue matched to the cent. Comparing whole rows is what caught the rounding, and a test for overlapping versions caught the last one.

## What it cost

The hourly parts come to about $0.09 an hour, so I estimate a three-hour session at under $1. That comes from AWS prices, and I will replace it when the bill settles. I removed all 54 of those resources the same day. The storage layer is still up while I decide whether to keep the data.

## Before I would use it for a real shop

1. Watch the source tables for new columns and raise an alarm. This is the first thing I would build.
2. Test the full reload, and write down how long it takes.
3. Move the database and DMS onto private addresses. I used public ones, with a firewall, to avoid paying for a NAT gateway.
4. Run dbt on a proper schedule. I started it by hand.
5. Run the database in two zones, so one failure doesn't stop the shop.

## See for yourself

The code, results and screenshots are in the [repository](../README.md). You can run the laptop version with three commands and no AWS account.

If you already run DMS in production, try adding a column on a test table and look for its value at the other end. Don't wait for an error to tell you.
