"""Mark the detector against the planted anomalies. This is the only code that may read the planted file."""

import json
import os
from datetime import date
from pathlib import Path

import duckdb

METRICS = {
    "orders": ("sales_spike", "sales_drop"),
    "refunds": ("refund_spike",),
    "payment_failure_rate": ("payment_outage",),
}


def score(found: list[tuple[date, str]], planted: list[dict]) -> dict[str, dict]:
    result = {}
    for metric, kinds in METRICS.items():
        truth = {date.fromisoformat(str(a["start_date"])) for a in planted if a["kind"] in kinds}
        flagged = {day for day, name in found if name == metric}
        hits = truth & flagged
        result[metric] = {
            "planted": len(truth),
            "found": len(hits),
            "missed": sorted(map(str, truth - flagged)),
            "false_alarms": sorted(map(str, flagged - truth)),
            "precision": len(hits) / len(flagged) if flagged else None,
            "recall": len(hits) / len(truth) if truth else None,
        }
    return result


def not_covered(planted: list[dict]) -> list[str]:
    """Planted kinds that no metric looks for. They count as neither found nor missed, so say so."""
    covered = {kind for kinds in METRICS.values() for kind in kinds}
    return sorted({a["kind"] for a in planted} - covered)


def main() -> None:
    planted = json.loads(Path("data/planted_anomalies.json").read_text())["anomalies"]
    with duckdb.connect(os.environ.get("DUCKDB_PATH", "data/warehouse.duckdb"), read_only=True) as warehouse:
        found = warehouse.execute("select date_day, metric from gold.mart_anomalies where is_anomaly").fetchall()
        days = warehouse.execute(
            "select count(*) from gold.mart_anomalies where has_enough_history and metric = 'orders'"
        ).fetchone()[0]
    print(f"LOCAL anomaly score over {days} days")
    for metric, r in score(found, planted).items():
        precision = "n/a" if r["precision"] is None else f"{r['precision']:.0%}"
        print(f"{metric:<21} found {r['found']} of {r['planted']} planted, precision {precision}")
        if r["missed"]:
            print(f"{'':<21} missed {', '.join(r['missed'])}")
        if r["false_alarms"]:
            print(f"{'':<21} false alarms {', '.join(r['false_alarms'])}")
    print(f"Not looked for: {', '.join(not_covered(planted)) or 'nothing'}")


if __name__ == "__main__":
    main()
