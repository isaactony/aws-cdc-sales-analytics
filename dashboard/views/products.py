import streamlit as st

from dashboard import metrics, ui
from dashboard.data import load

RISKS = {"Out of stock": "⛔ Out of stock", "Under a week": "⚠️ Under a week", "Time to reorder": "🔁 Time to reorder"}


def render(cut) -> None:
    items = cut.now(load("products"))
    if ui.empty(items, "sales"):
        return
    before = cut.before(load("products"))
    ui.tiles(
        [
            ("Goods sold", "item_revenue", ui.kes, "up", "After discounts, before delivery fees"),
            ("Profit", "profit", ui.kes, "up", "Goods sold, less their cost and refunds"),
            ("Margin", "margin", ui.percent, "up", "Profit as a share of goods sold"),
            ("Discounts", "discounts", ui.kes, "none", None),
            ("Refunds", "refunds", ui.kes, "down", "On items sold in this period. Recent sales may still be refunded"),
        ],
        metrics.products(items),
        metrics.products(before) if before is not None else None,
    )

    def summed(key: list[str]):
        frame = items.groupby(key, as_index=False)[["units", "item_revenue", "item_cost", "discounts", "refunds"]].sum()
        frame["profit"] = frame["item_revenue"] - frame["item_cost"] - frame["refunds"]
        frame["margin"] = frame["profit"] / frame["item_revenue"].where(frame["item_revenue"] > 0)
        return frame

    left, right = st.columns(2)
    with left:
        frame = summed(["category"]).sort_values("profit", ascending=False)
        ui.chart(
            "Profit by category", "KES after cost and refunds", ui.bars(frame, "category", "profit", ui.kes), frame
        )
    with right:
        frame = summed(["category"]).sort_values("margin", ascending=False)
        note = "Profit as a share of goods sold"
        ui.chart("Margin by category", note, ui.bars(frame, "category", "margin", ui.percent), frame)

    products = summed(["product_name", "category"])
    left, right = st.columns(2)
    with left:
        frame = products.sort_values("profit", ascending=False).head(10)
        note = "The 10 products that earned the most, KES"
        ui.chart("Best earners", note, ui.bars(frame, "product_name", "profit", ui.kes), frame, 380)
    with right:
        frame = products.sort_values("profit").head(10)
        note = "The 10 products that earned the least, KES. Below zero means a loss"
        ui.chart("Worst earners", note, ui.bars(frame, "product_name", "profit", ui.kes), frame, 380)

    st.subheader("Stock right now")
    st.caption(
        "Days left assumes sales continue at the pace of the last 28 days. Only the category filter applies here."
    )
    stock = load("stock")
    if cut.where.get("category"):
        stock = stock[stock["category"].isin(cut.where["category"])]
    columns = st.columns(4)
    for column, risk in zip(columns, RISKS, strict=False):
        column.metric(risk, ui.count((stock["risk"] == risk).sum()), border=True)
    columns[3].metric(
        "Estimated lost sales",
        ui.kes(stock["estimated_lost_sales"].sum()),
        border=True,
        help="Days out of stock times the daily pace. A low estimate, because the pace includes the empty days",
    )
    short = stock[stock["risk"].isin(RISKS)].sort_values(
        ["estimated_lost_sales", "days_of_cover"], ascending=[False, True]
    )
    if short.empty:
        st.success("Every product has enough stock.", icon=":material/check_circle:")
        return
    shown = ["risk", "product_name", "category", "quantity_on_hand", "daily_units", "days_of_cover"]
    st.dataframe(
        short.assign(risk=short["risk"].map(RISKS)).round({"estimated_lost_sales": 0})[
            [*shown, "days_out_of_stock", "estimated_lost_sales"]
        ],
        hide_index=True,
        width="stretch",
        column_config={
            "risk": "Risk",
            "product_name": "Product",
            "category": "Category",
            "quantity_on_hand": "In stock",
            "daily_units": st.column_config.NumberColumn("Sold a day", format="%.1f"),
            "days_of_cover": st.column_config.NumberColumn("Days left", format="%.1f"),
            "days_out_of_stock": "Days empty",
            "estimated_lost_sales": st.column_config.NumberColumn("Lost sales (KES)", format="localized"),
        },
    )
