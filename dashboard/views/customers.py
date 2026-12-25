import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import metrics, ui
from dashboard.data import load

# What to do about each group, best customers first
ACTIONS = {
    "Champions": "Early access and thanks. Don't spend discounts on them",
    "Loyal": "Suggest related products after each order",
    "Big buyers slipping away": "Call or message first. They were worth a lot and have gone quiet",
    "New or promising": "Win the second order within a month",
    "Cooling down": "One reminder with a small offer",
    "Lost": "Leave them out of paid campaigns",
}


def cohort_chart(frame: pd.DataFrame) -> tuple[go.Figure, pd.DataFrame]:
    c = ui.COLOURS
    frame = frame[frame["months_since_first"] > 0]
    grid = frame.pivot(index="cohort_month", columns="months_since_first", values="retention")
    names = pd.to_datetime(grid.index).strftime("%b %Y")
    figure = go.Figure(
        go.Heatmap(
            z=grid, x=list(grid.columns), y=names, xgap=2, ygap=2, colorscale=c["ramp"], hoverongaps=False,
            colorbar={"tickformat": ".0%", "thickness": 10, "outlinewidth": 0},
            hovertemplate="First bought %{y}<br>Month %{x}: %{z:.1%} bought again<extra></extra>",
        )
    )  # fmt: skip
    figure.update_yaxes(autorange="reversed", showgrid=False, type="category")
    figure.update_xaxes(showgrid=False, title="Months since the first purchase", dtick=1)
    table = (grid * 100).round(1).rename(columns=lambda m: f"month {m} %")
    table.insert(0, "first bought", names)
    return figure, table


def render(cut) -> None:
    purchases = cut.now(load("purchases"))
    if ui.empty(purchases, "purchases"):
        return
    before = cut.before(load("purchases"))
    ui.tiles(
        [
            ("Buyers", "buyers", ui.count, "up", "Different customers who paid for an order"),
            ("New buyers", "new", ui.count, "up", "Their first paid order that we know of"),
            ("Returning share", "returning_share", ui.percent, "up", "Buyers who had bought before this period"),
            ("Revenue per buyer", "revenue_per_buyer", ui.kes, "up", None),
        ],
        metrics.customers(purchases),
        metrics.customers(before) if before is not None else None,
    )
    st.caption("History starts in June 2025, so in the first months some returning customers are counted as new.")

    st.subheader("The whole customer base")
    st.caption("These use all history. The filters above don't change them.")
    figure, table = cohort_chart(load("cohorts"))
    ui.chart(
        "Who comes back",
        "Share of each month's first-time buyers who bought again, by month",
        figure,
        table,
        height=460,
    )
    segments = load("segments").set_index("segment").reindex(list(ACTIONS)).dropna().reset_index()
    left, right = st.columns(2)
    with left:
        ui.chart(
            "Customers by segment",
            "Grouped by how recently, how often and how much they buy",
            ui.bars(segments, "segment", "customers", ui.count),
            segments[["segment", "customers"]],
        )
    with right:
        ui.chart(
            "Net revenue by segment",
            "KES over all history, after refunds",
            ui.bars(segments, "segment", "net_revenue", ui.kes),
            segments[["segment", "net_revenue"]],
        )
    st.dataframe(
        segments.assign(action=segments["segment"].map(ACTIONS))[
            ["segment", "purchases", "days_since_last_order", "action"]
        ],
        hide_index=True,
        width="stretch",
        column_config={
            "segment": "Segment",
            "purchases": st.column_config.NumberColumn("Orders each", format="%.1f"),
            "days_since_last_order": st.column_config.NumberColumn("Days since last order", format="%.0f"),
            "action": st.column_config.TextColumn("What to do", width="large"),
        },
    )
