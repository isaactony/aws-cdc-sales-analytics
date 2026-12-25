"""python -m generator backfill | live"""

import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path

from generator import backfill, config, db, live


def main() -> None:
    parser = argparse.ArgumentParser(prog="generator", description="Synthetic Kenyan shop")
    commands = parser.add_subparsers(dest="command", required=True)
    b = commands.add_parser("backfill", help="replace the shop with 18 months of history")
    b.add_argument("--seed", type=int, default=config.SEED)
    b.add_argument("--as-of", type=date.fromisoformat, default=config.AS_OF, help="history ends here")
    b.add_argument("--anomalies-file", type=Path, default=Path("data/planted_anomalies.json"))
    b.add_argument("--replace-remote", action="store_true", help="allow replacing a database that isn't local")
    lv = commands.add_parser("live", help="keep the shop busy with inserts, updates and deletes")
    lv.add_argument("--seed", type=int, default=config.SEED)
    lv.add_argument("--rate", type=float, default=5, help="transactions a second")
    lv.add_argument("--events", type=int, default=300, help="stop after this many transactions")
    args = parser.parse_args()

    if args.command == "live":
        with db.connect() as conn:
            live.run(conn, seed=args.seed, rate=args.rate, events=args.events)
        return

    if not db.is_local(db.url()) and not args.replace_remote:
        sys.exit("DATABASE_URL isn't local and backfill drops the shop schema. Add --replace-remote if you mean it.")
    started = time.perf_counter()
    tables, anomalies = backfill.build(seed=args.seed, as_of=args.as_of)
    built = time.perf_counter()
    with db.connect() as conn:
        db.load(conn, tables)
        stored = backfill.checksum(db.read(conn))
    if stored != backfill.checksum(tables):
        sys.exit("The database does not match what was generated")
    args.anomalies_file.parent.mkdir(parents=True, exist_ok=True)
    note = {"seed": args.seed, "as_of": args.as_of, "checksum": stored, "anomalies": anomalies}
    args.anomalies_file.write_text(json.dumps(note, indent=2, default=str) + "\n")
    print(
        f"LOCAL backfill  seed {args.seed}  history ends {args.as_of}" if db.is_local(db.url()) else "REMOTE backfill"
    )
    for table, rows in tables.items():
        print(f"  {table:<12}{len(rows):>9,}")
    print(f"  {'total':<12}{sum(map(len, tables.values())):>9,}")
    print(f"built in {built - started:.1f}s, loaded and read back in {time.perf_counter() - built:.1f}s")
    print(f"checksum {stored[:16]}  (generated rows and database rows match)")
    print(f"{len(anomalies)} planted anomalies written to {args.anomalies_file}")


if __name__ == "__main__":
    main()
