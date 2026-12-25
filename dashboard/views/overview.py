import pandas as pd
import streamlit as st

from dashboard import metrics, ui
from dashboard.data import load

NAMES = {"orders": "Orders placed", "refunds": "Refunds", "payment_failure_rate": "Payment failure rate (%)"}


def render(cut) -> None:
    orders = cut.now(load("orders"))
    if ui.empty(orders, "orders"):
        return

    def headline(pick) -> dict | None:
        frames = {name: pick(load(name)) for name in ("orders", "payments", "refunds")}
        if frames["orders"] is None:
            return None
        return (
            metrics.sales(frames["orders"])
            | metrics.payments(frames["payments"])
            | {"refunded": frames["refunds"]["amount"].sum()}
        )

    ui.tiles(
        [
            ("Revenue", "revenue", ui.kes, "up", "What paid customers were charged, delivery included"),
            ("Paid orders", "sales", ui.count, "up", "Orders that were paid, shipped or delivered"),
            ("Average order", "average_order", ui.kes, "up", "Revenue divided by paid orders"),
            ("Refunded", "refunded", ui.kes, "down", "Money sent back in this period, whenever the order was placed"),
            ("Payment failures", "failure_rate", ui.percent, "down", "Failed tries as a share of all tries to pay"),
        ],
        headline(cut.now),
        headline(cut.before),
    )

    series, step = ui.by_time(orders, ["revenue"], cut.start, cut.end)
    earlier = cut.before(load("orders"))
    shift = pd.Timedelta(days=cut.days)
    past = ui.by_time(earlier, ["revenue"], cut.start - shift, cut.end - shift)[0] if earlier is not None else None
    table = series.reset_index(names=step)
    if past is not None:
        table["period before"] = past["revenue"].to_numpy()
    figure = ui.trend(series["revenue"], None if past is None else past["revenue"], ui.kes)
    ui.chart(f"Revenue by {step}", "KES, by the day the order was placed", figure, table)

    left, right = st.columns(2)
    with left:
        frame = cut.now(load("categories")).groupby("category", as_index=False)["item_revenue"].sum()
        frame = frame.sort_values("item_revenue", ascending=False)
        note = "KES of goods sold, after discounts and before delivery fees"
        ui.chart("Revenue by category", note, ui.bars(frame, "category", "item_revenue", ui.kes), frame)
    with right:
        frame = orders.groupby("region", as_index=False)["revenue"].sum().sort_values("revenue", ascending=False)
        ui.chart(
            "Revenue by region", "KES, by where the customer lived", ui.bars(frame, "region", "revenue", ui.kes), frame
        )

    st.subheader("Unusual days")
    found = load("anomalies")
    found = found[found["is_anomaly"] & pd.to_datetime(found["date_day"]).between(cut.start, cut.end)]
    st.caption(
        "Flagged by comparing each day with the weeks before it, for the whole shop. Region and channel don't apply."
    )
    if found.empty:
        st.success("Nothing unusual in this period.", icon=":material/check_circle:")
        return
    st.dataframe(
        found.assign(
            date_day=pd.to_datetime(found["date_day"]).dt.strftime("%-d %b %Y"),
            metric=found["metric"].map(NAMES),
            direction=found["direction"].map({"high": "▲ Higher than usual", "low": "▼ Lower than usual"}),
        )[["date_day", "metric", "direction", "actual", "expected"]].rename(
            columns={
                "date_day": "Day",
                "metric": "What",
                "direction": "Signal",
                "actual": "Actual",
                "expected": "Usual",
            }
        ),
        hide_index=True,
        width="stretch",
        column_config={k: st.column_config.NumberColumn(format="%.1f") for k in ("Actual", "Usual")},
    )
