"""Check the real database, including what the change log says. test_decoding is the plugin DMS will use."""

import psycopg
import pytest

from generator import backfill, db, live

pytestmark = pytest.mark.integration
SLOT = "phase1_test"


@pytest.fixture(scope="module")
def changes(database):
    """Run live mode once with a replication slot open, then read what the slot saw."""
    database.execute("select pg_create_logical_replication_slot(%s, 'test_decoding')", (SLOT,))
    try:
        shop = live.run(database, seed=11, rate=10_000, events=300, quiet=True)
        log = [r[0] for r in database.execute("select data from pg_logical_slot_get_changes(%s, null, null)", (SLOT,))]
    finally:
        database.execute("select pg_drop_replication_slot(%s)", (SLOT,))
    return shop, [line for line in log if line.startswith("table shop.")]


def test_loaded_rows_match_the_generator(shop, database):
    """Must run first, before live mode changes anything."""
    assert backfill.checksum(db.read(database)) == backfill.checksum(shop[0])


def test_new_ids_continue_after_the_backfill(database):
    highest = database.execute("select max(order_id) from orders").fetchone()[0]
    upcoming = database.execute("select nextval(pg_get_serial_sequence('shop.orders', 'order_id'))").fetchone()[0]
    assert upcoming == highest + 1


def test_live_mode_inserts_updates_and_deletes(changes):
    shop, log = changes
    seen = {operation: sum(f": {operation.upper()}: " in line for line in log) for operation in ("insert", "update")}
    seen["delete"] = sum(": DELETE: " in line for line in log)
    counted = {o: sum(n for (_, op), n in shop.writes.items() if op == o) for o in seen}
    assert seen == counted
    assert all(seen.values())


def test_live_mode_changes_every_table(changes):
    assert {table for table, _ in changes[0].writes} == set(backfill.COLUMNS)


def test_deletes_carry_the_whole_row(changes):
    deleted = [line for line in changes[1] if line.startswith("table shop.orders: DELETE:")]
    assert deleted
    assert all("total_amount[numeric]:" in line and "customer_id[bigint]:" in line for line in deleted)


def test_updates_carry_the_old_row(changes):
    moved = [line for line in changes[1] if line.startswith("table shop.customers: UPDATE:")]
    assert moved and all("old-key:" in line and "new-tuple:" in line for line in moved)


def test_totals_still_add_up_after_live_mode(database, changes):
    wrong = database.execute(
        "select count(*) from orders o join (select order_id, sum(line_total) s from order_items group by 1) i"
        " using (order_id) where i.s <> o.subtotal - o.discount_amount"
    ).fetchone()[0]
    childless = database.execute(
        "select count(*) from orders o where not exists (select 1 from order_items i where i.order_id = o.order_id)"
    ).fetchone()[0]
    assert (wrong, childless) == (0, 0)


def test_the_schema_refuses_bad_totals(database):
    with pytest.raises(psycopg.errors.CheckViolation):
        database.execute("update orders set total_amount = total_amount + 1 where order_id = 1")
