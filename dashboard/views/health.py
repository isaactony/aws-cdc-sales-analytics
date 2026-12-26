from datetime import UTC, datetime

import pandas as pd
import streamlit as st

from dashboard import ui
from dashboard.data import SOURCE, load


def ago(moment: pd.Timestamp, now: datetime) -> str:
    seconds = max(0, (now.replace(tzinfo=None) - moment).total_seconds())
    for size, name in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if seconds >= size:
            number = int(seconds // size)
            return f"{number} {name}{'s' if number > 1 else ''} ago"
    return "Just now"


def seconds(value: float | None) -> str:
    if value is None or pd.isna(value):
        return "No changes yet"
    return f"{value:.1f} s" if value < 120 else f"{value / 60:.1f} min"


def render(cut=None) -> None:
    health, failed, checks = load("health"), load("failed_records"), load("reconciliation")
    if ui.empty(health, "events"):
        return
    wrong = None if checks.empty else int(checks[["missing", "extra", "different"]].to_numpy().sum())
    columns = st.columns(4)
    columns[0].metric("Newest event arrived", ago(health["last_arrival_at"].max(), datetime.now(UTC)), border=True)
    columns[1].metric("Events in bronze", ui.count(health["events"].sum()), border=True)
    columns[2].metric("Failed records", ui.count(failed["records"].sum()), border=True, help="Refused by the transform")
    columns[3].metric("Rows that don't match", "Not checked" if wrong is None else ui.count(wrong), border=True)

    if wrong is None:
        st.info("No comparison with Postgres yet. Run `make reconcile`.", icon=":material/info:")
    elif wrong:
        st.error(f"{wrong:,} rows differ between Postgres and the warehouse.", icon=":material/error:")
    else:
        when = pd.to_datetime(checks["checked_at_us"].iloc[0], unit="us")
        text = f"Every row matched Postgres at the last check, {ago(when, datetime.now(UTC)).lower()}."
        st.success(text, icon=":material/check_circle:")
    if len(failed):
        st.warning("Some records were refused. They were set aside, not lost.", icon=":material/warning:")
        st.dataframe(failed.rename(columns={"reason": "Reason", "records": "Records"}), hide_index=True)

    changes = health.melt("table_name", ["inserts", "updates", "deletes"], "kind", "changes")
    st.subheader("What came in")
    shown = ["table_name", "loaded", "inserts", "updates", "deletes", "duplicates"]
    st.caption(f"{changes['changes'].sum():,.0f} changes since the full load. Silver removes repeat deliveries.")
    st.dataframe(
        health.sort_values("events", ascending=False)[shown],
        hide_index=True,
        width="stretch",
        column_config={name: name.replace("_name", "").capitalize() for name in shown},
    )

    st.subheader("Time from commit to the transform")
    if SOURCE == "Local data":
        st.caption("On a laptop this only shows how long changes waited for `make sync`. It is not an AWS result.")
    else:
        st.caption(
            "When the Lambda handled each change. Firehose then waits up to a minute before the row can be read."
        )
    late = health.dropna(subset=["p50_seconds"]).sort_values("p95_seconds", ascending=False)
    if not ui.empty(late, "changes"):
        frame = late.assign(median=late["p50_seconds"].map(seconds), slowest=late["p95_seconds"].map(seconds))
        st.dataframe(
            frame[["table_name", "median", "slowest"]],
            hide_index=True,
            width="stretch",
            column_config={"table_name": "Table", "median": "Half arrived within", "slowest": "95% arrived within"},
        )

    if len(checks):
        st.subheader("Rows in Postgres and in the warehouse")
        shown = ["table_name", "source_rows", "target_rows", "missing", "extra", "different"]
        st.dataframe(
            checks[shown].sort_values("source_rows", ascending=False),
            hide_index=True,
            width="stretch",
            column_config={"table_name": "Table"}
            | {
                name: st.column_config.NumberColumn(label, format="localized")
                for name, label in zip(shown[1:], ["Postgres", "Silver", "Missing", "Extra", "Different"], strict=True)
            },
        )
