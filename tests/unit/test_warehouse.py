import duckdb

from cdc_simulator import warehouse


def test_a_new_full_load_leaves_nothing_from_the_one_before():
    with duckdb.connect() as conn:
        warehouse.create(conn)
        conn.execute("create schema silver; create table silver.int_products_history as select 'old' as version_key")
        conn.execute("insert into bronze.failed_records values (1, 'old')")
        warehouse.create(conn)
        tables = conn.execute("select table_schema, table_name from information_schema.tables").fetchall()
        assert not [name for schema, name in tables if schema == "silver"]
        assert conn.execute("select count(*) from bronze.failed_records").fetchone() == (0,)
