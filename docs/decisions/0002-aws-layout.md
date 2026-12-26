# 0002: How the AWS side is laid out

**Status:** the base layer runs on AWS. The pipeline layer is written, tested and planned, but not yet built.

## Two layers

| Layer | Holds | Cost | Lives |
|---|---|---|---|
| `terraform/base` | Budget, S3 bucket, Glue databases, Athena workgroup, alert topic | No hourly charge. Pays only for storage and queries | Until phase 8 |
| `terraform/pipeline` | RDS, DMS, Kinesis, Lambda, Firehose, alarms | About $0.09 an hour, busy or idle | One session at a time |

The expensive layer can go down each evening while the tables stay, so dbt and the dashboard still work.

## Choices

| Choice | Why | What we give up |
|---|---|---|
| Postgres and DMS have public addresses | A NAT gateway costs about $0.045 an hour, half as much again as the whole pipeline | In production both belong in private subnets with VPC endpoints |
| Postgres accepts one laptop address and the DMS security group | Nothing else can connect, and TLS is required | A new home address needs a new apply |
| DMS signs in as its own user, which can only read the shop | A leaked DMS secret can't change an order | It can't capture table changes itself. Phase 6 tests a new column |
| Passwords go in as write-only values | They never reach the Terraform state or plan file | If an apply stops halfway, raise `password_version` to set them again |
| Postgres drops a slot that falls 4 GB behind | An abandoned slot can't fill the disk and stop the shop | That slot then needs a new full load |
| DMS writes a heartbeat row every 5 minutes | On a quiet database the slot still moves forward | One tiny extra table, outside the shop schema |
| The DMS task never starts by itself | Firehose reads from the newest record, so it must be ready first | One more step, which a script will do in order |
| Bronze tables are not in Terraform | Firehose refuses Iceberg tables made through the Glue SDK, so Athena creates them | Two tools own the catalog |
| One Firehose for eight tables | The Lambda names the table for each record | One slow table could hold up the rest |
| Terraform state stays on the laptop | One person, a few hours | A team would keep it in S3 with locking |

Checks from the security scanner that we don't follow are listed in [.checkov.yml](../../.checkov.yml), each with its reason.

## Found in a rehearsal on Athena

On 26 December 2026, simulated change records went through the real Athena, with a laptop Postgres in place of RDS and DMS. This is not a pipeline result, but it found two faults before the hourly billing started:

- **Athena views can't hold microseconds.** The staging views failed to build. On Athena, staging is now part of each silver query.
- **`from_iso8601_timestamp` cuts microseconds to milliseconds.** Revenue still matched, but the row comparison found 55,967 orders with a slightly different time. `from_iso8601_timestamp_nanos` keeps them.

## To prove in phase 5

The docs leave these open, so they get checked on the first real run:

- The shape of real DMS records, against the local simulator.
- The names Firehose gives the Kinesis sequence and arrival time in the Lambda event.
- The task name CloudWatch uses for the DMS alarm.
- Whether Firehose's permissions are enough. They are scoped to the bronze database, and the AWS examples are wider.
- Whether the slot alarm sees a slot that nobody is reading.
