import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import metrics, ui
from dashboard.data import load

CHANNELS = {"app": "App", "web": "Website", "whatsapp": "WhatsApp"}
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def heatmap(orders: pd.DataFrame, cut) -> tuple[go.Figure, pd.DataFrame]:
    c = ui.COLOURS
    grid = orders.assign(weekday=orders["day"].dt.day_of_week).pivot_table(
        index="weekday", columns="hour", values="sales", aggfunc="sum", fill_value=0
    )
    grid = grid.reindex(index=range(7), columns=range(24), fill_value=0)
    # Divide by how often each weekday came round, or a longer weekday count would look busier
    times = pd.Series(pd.date_range(cut.start, cut.end).day_of_week).value_counts().reindex(range(7), fill_value=0)
    average = grid.div(times.where(times > 0), axis=0)
    figure = go.Figure(
        go.Heatmap(
            z=average, x=list(range(24)), y=WEEKDAYS, xgap=2, ygap=2, colorscale=c["ramp"],
            colorbar={"title": None, "thickness": 10, "outlinewidth": 0},
            hovertemplate="%{y} %{x}:00<br>%{z:.1f} paid orders<extra></extra>",
        )
    )  # fmt: skip
    figure.update_yaxes(autorange="reversed", showgrid=False)
    figure.update_xaxes(showgrid=False, tickvals=list(range(0, 24, 3)), ticktext=[f"{h}:00" for h in range(0, 24, 3)])
    table = average.round(2).rename(columns=str)
    table.insert(0, "weekday", WEEKDAYS)
    return figure, table


def render(cut) -> None:
    orders = cut.now(load("orders"))
    if ui.empty(orders, "orders"):
        return
    before = cut.before(load("orders"))
    ui.tiles(
        [
            ("Revenue", "revenue", ui.kes, "up", "What paid customers were charged, delivery included"),
            ("Paid orders", "sales", ui.count, "up", None),
            ("Average order", "average_order", ui.kes, "up", None),
            ("Units sold", "units", ui.count, "up", None),
            ("Discounts given", "discounts", ui.kes, "none", "Taken off paid orders"),
        ],
        metrics.sales(orders),
        metrics.sales(before) if before is not None else None,
    )
    shift = pd.Timedelta(days=cut.days)
    now, step = ui.by_time(orders, ["sales", "revenue"], cut.start, cut.end)
    past = None if before is None else ui.by_time(before, ["sales", "revenue"], cut.start - shift, cut.end - shift)[0]
    left, right = st.columns(2)
    with left:
        ui.chart(
            f"Paid orders by {step}",
            "Number of orders",
            ui.trend(now["sales"], None if past is None else past["sales"], ui.count),
            now[["sales"]].reset_index(names=step),
        )
    with right:
        value = (now["revenue"] / now["sales"].where(now["sales"] > 0)).rename("average order")
        old = None if past is None else past["revenue"] / past["sales"].where(past["sales"] > 0)
        ui.chart(
            f"Average order by {step}",
            "KES per paid order",
            ui.trend(value, old, ui.kes),
            value.to_frame().reset_index(names=step),
        )

    figure, table = heatmap(orders, cut)
    ui.chart("When people buy", "Average paid orders in each hour, Nairobi time", figure, table, height=300)

    left, right = st.columns(2)
    with left:
        frame = cut.now(load("categories")).groupby("category", as_index=False)[["item_revenue", "units"]].sum()
        frame = frame.sort_values("units", ascending=False)
        ui.chart("Units by category", "Items sold", ui.bars(frame, "category", "units", ui.count), frame)
    with right:
        frame = orders.groupby("channel", as_index=False)[["revenue", "sales"]].sum()
        frame = frame.sort_values("revenue", ascending=False)
        frame["channel"] = frame["channel"].map(lambda c: CHANNELS.get(c, c))
        ui.chart("Revenue by channel", "KES", ui.bars(frame, "channel", "revenue", ui.kes), frame)
