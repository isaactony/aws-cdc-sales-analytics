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
