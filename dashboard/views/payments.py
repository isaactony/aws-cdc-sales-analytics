import pandas as pd
import streamlit as st

from dashboard import metrics, ui
from dashboard.data import load

METHODS = {"mpesa": "M-Pesa", "card": "Card", "airtel_money": "Airtel Money", "bank_transfer": "Bank transfer"}
REASONS = {"wrong_pin": "Wrong PIN", "3ds_failed": "3-D Secure failed"}
STEPS = {
    "placed": "Placed",
    "tried_to_pay": "Tried to pay",
    "sales": "Paid",
    "shipped": "Shipped",
    "delivered": "Delivered",
}


def render(cut) -> None:
    payments, deliveries = cut.now(load("payments")), cut.now(load("deliveries"))
    if ui.empty(payments, "payments"):
        return
    old_payments, old_deliveries = cut.before(load("payments")), cut.before(load("deliveries"))
    ui.tiles(
        [
            ("Payment failures", "failure_rate", ui.percent, "down", "Failed tries as a share of all tries"),
            (
                "Orders lost to failures",
                "lost_orders",
                ui.count,
                "down",
                "The last try failed and the order was cancelled",
            ),
            ("Revenue lost to failures", "lost_revenue", ui.kes, "down", "The value of those orders"),
            ("Late deliveries", "late_rate", ui.percent, "down", "Delivered after the promised time"),
        ],
        metrics.payments(payments) | metrics.deliveries(deliveries),
        metrics.payments(old_payments) | metrics.deliveries(old_deliveries) if old_payments is not None else None,
    )

    left, right = st.columns(2)
    with left:
        orders = cut.now(load("orders"))
        funnel = pd.DataFrame({"step": STEPS.values(), "orders": [orders[key].sum() for key in STEPS]})
        note = "Orders placed in this period that reached each step"
        ui.chart("From order to doorstep", note, ui.bars(funnel, "step", "orders", ui.count), funnel, 300)
    with right:
        reasons = cut.now(load("failure_reasons")).groupby("reason", as_index=False)["failures"].sum()
        reasons["reason"] = reasons["reason"].map(lambda r: REASONS.get(r, r.replace("_", " ").capitalize()))
        reasons = reasons.sort_values("failures", ascending=False)
        figure = ui.bars(reasons, "reason", "failures", ui.count)
        ui.chart("Why payments fail", "Failed tries by the reason given", figure, reasons, 300)

    methods = payments.groupby("method", as_index=False)[["attempts", "failures", "lost_orders", "lost_revenue"]].sum()
    methods["failure rate"] = methods["failures"] / methods["attempts"]
    methods["method"] = methods["method"].map(METHODS)
    left, right = st.columns(2)
    with left:
        frame = methods.sort_values("failure rate", ascending=False)
        figure = ui.bars(frame, "method", "failure rate", ui.percent)
        ui.chart("Failure rate by method", "Failed tries as a share of all tries", figure, frame, 260)
    with right:
        frame = methods.sort_values("lost_revenue", ascending=False)
        figure = ui.bars(frame, "method", "lost_revenue", ui.kes)
        ui.chart("Revenue lost by method", "KES, counted against the method of the last try", figure, frame, 260)

    with st.container(border=True):
        st.markdown("**What if payments failed less often?**")
        cut_by = st.slider("Cut the chance of each failure by", 0, 100, 20, step=5, format="%d%%", key="cut_by") / 100
        orders_saved, revenue_saved = metrics.saved_by_cut(payments, cut_by)
        one, two = st.columns(2)
        one.metric("Orders saved", ui.count(orders_saved))
        two.metric("Revenue saved", ui.kes(revenue_saved))
        st.caption(
            "An estimate for this period. It assumes each try fails independently, "
            "and that a customer whose payment works keeps the order."
        )

    st.subheader("Deliveries")
    if ui.empty(deliveries, "deliveries"):
        return
    left, right = st.columns(2)
    with left:
        frame = deliveries.assign(late=deliveries["delivered"].where(deliveries["is_late"], 0))
        frame = frame.groupby("region", as_index=False)[["delivered", "late"]].sum()
        frame["late share"] = frame["late"] / frame["delivered"]
        frame = frame.sort_values("late share", ascending=False)
        figure = ui.bars(frame, "region", "late share", ui.percent)
        ui.chart("Late deliveries by region", "Share delivered after the promised time", figure, frame)
    with right:
        found = metrics.deliveries(deliveries)
        frame = pd.DataFrame(
            {"delivery": ["Late", "On time"], "refunded": [found["refund_rate_late"], found["refund_rate_on_time"]]}
        ).dropna()
        figure = ui.bars(frame, "delivery", "refunded", ui.percent)
        ui.chart("Do late orders get refunded more?", "Share of delivered orders with a refund", figure, frame)
