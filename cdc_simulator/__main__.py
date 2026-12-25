"""python -m cdc_simulator load | sync"""

import argparse
import os
import time
from pathlib import Path

import duckdb

from cdc_simulator import capture, warehouse
from generator import db


def main() -> None:
    parser = argparse.ArgumentParser(prog="cdc_simulator", description="A local stand-in for DMS, Kinesis and Firehose")
    parser.add_argument("command", choices=["load", "sync"], help="load: full load. sync: changes since the last run")
    command = parser.parse_args().command
    path = Path(os.environ.get("DUCKDB_PATH", "data/warehouse.duckdb"))
    path.parent.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    with db.connect() as conn, duckdb.connect(str(path)) as target:
        if command == "load":
            capture.start(conn)
            warehouse.create(target)
            counts = warehouse.append(target, map(capture.to_bytes, capture.full_load(conn)))
        else:
            counts = warehouse.append(target, map(capture.to_bytes, capture.changes(conn)))
    print(f"LOCAL {'full load' if command == 'load' else 'changes'} into bronze")
    for table, n in counts.items():
        print(f"  {table:<12}{n:>9,}")
    print(f"  {'total':<12}{sum(counts.values()):>9,}  in {time.perf_counter() - started:.1f}s")


if __name__ == "__main__":
    main()
