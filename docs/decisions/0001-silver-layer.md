# 1. How silver turns events into rows

**The problem.** DMS, Kinesis and Firehose can each deliver a change more than once, and changes can arrive out of order. Bronze keeps everything exactly as it came.

**What we do**

- **Order** by commit time, then log position, then record number inside the transaction, then Kinesis sequence. Two changes in one transaction share a commit time, so commit time alone can't decide.
- **Compete, don't overwrite.** Each run compares new events with the row already stored and keeps the newest. A late old event loses.
- **Give each change an ID** made from its content and place in the log. A repeated delivery gets the same ID.
- **Keep deleted rows, marked.** If the row were removed, a late older event would bring it back to life. Gold filters them out.
- **Build history from the log**, not with `dbt snapshot`. A snapshot sees the state when it runs. If a customer moves twice between runs, it misses one.
- **Full load rows sort first.** They have no commit time. The replication slot opens before the copy starts, so any change made during the copy is also in the log and wins.

**What it costs**

- A new full load must start with empty bronze tables and a dbt full refresh. Old changes would otherwise beat the newly loaded rows.
- Gold tables are rebuilt on each run. With 60,000 orders that is cheap, and deletes need no special care. At many millions of rows the facts should become incremental too.
- Erasing a customer hides them from silver's current rows and from the current version in gold, but bronze and the history still hold what was there. A real shop would also have to purge those.
