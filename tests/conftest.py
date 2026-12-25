import os
from contextlib import contextmanager

import pytest

from generator import backfill, db


@pytest.fixture(scope="session")
def shop():
    """The full default data set, built once."""
    return backfill.build()


@pytest.fixture(scope="session")
def database_server():
    """Makes throwaway databases, so tests never touch the shop you are working with."""
    base = db.url()
    if not db.is_local(base):
        pytest.exit("Integration tests only run against a local database")
    try:
        admin = db.connect(base)
    except Exception as error:
        if os.environ.get("CI"):
            raise
        pytest.skip(f"Local Postgres isn't running, try `make up` ({error.__class__.__name__})")

    @contextmanager
    def make(name):
        admin.execute(f"drop database if exists {name} with (force)")
        admin.execute(f"create database {name}")
        try:
            with db.connect(base.rsplit("/", 1)[0] + f"/{name}") as conn:
                yield conn
        finally:
            admin.execute(f"drop database if exists {name} with (force)")

    with admin:
        yield make


@pytest.fixture(scope="session")
def database(shop, database_server):
    with database_server("shop_test") as conn:
        db.load(conn, shop[0])
        yield conn
