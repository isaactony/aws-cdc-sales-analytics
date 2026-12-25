import os
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

from cdc_simulator import capture, warehouse
from generator import backfill


@pytest.fixture(scope="session")
def small_warehouse(tmp_path_factory):
    """A small shop, built through the real transform and dbt models. Needs no Postgres."""
    folder = tmp_path_factory.mktemp("dashboard")
    path = folder / "shop.duckdb"
    tables = backfill.build(seed=7, days=300, n_customers=900, n_products=60, n_orders=3000)[0]
    with duckdb.connect(str(path)) as conn:
        warehouse.create(conn)
        for table, rows in tables.items():
            messages = capture.load_messages(table, backfill.COLUMNS[table], rows)
            warehouse.append(conn, map(capture.to_bytes, messages))
    command = [str(Path(sys.executable).with_name("dbt")), "run", "--project-dir", "dbt", "--profiles-dir", "dbt"]
    env = os.environ | {"DUCKDB_PATH": str(path), "DBT_TARGET_PATH": str(folder / "t"), "DBT_LOG_PATH": str(folder)}
    result = subprocess.run(command, env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout[-3000:]
    return path


@pytest.fixture(autouse=True)
def use_small_warehouse(small_warehouse, monkeypatch):
    import streamlit as st

    monkeypatch.setenv("DUCKDB_PATH", str(small_warehouse))
    st.cache_data.clear()
    yield
    st.cache_data.clear()
