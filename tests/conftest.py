import os

import pytest

from generator import backfill, db


@pytest.fixture(scope="session")
def shop():
    """The full default data set, built once."""
    return backfill.build()


@pytest.fixture(scope="session")
def database(shop):
    """A separate test database, so tests never touch the shop you are working with."""
    base = db.url()
    if not db.is_local(base):
        pytest.exit("Integration tests only run against a local database")
    name = "shop_test"
    try:
        admin = db.connect(base)
    except Exception as error:
        if os.environ.get("CI"):
            raise
        pytest.skip(f"Local Postgres isn't running, try `make up` ({error.__class__.__name__})")
    with admin:
        admin.execute(f"drop database if exists {name} with (force)")
        admin.execute(f"create database {name}")
        with db.connect(base.rsplit("/", 1)[0] + f"/{name}") as conn:
            db.load(conn, shop[0])
            yield conn
        admin.execute(f"drop database if exists {name} with (force)")
