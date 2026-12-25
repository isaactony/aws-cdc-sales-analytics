"""Every headline number, worked out in one place so tests can check it against SQL."""

import pandas as pd


def ratio(top: float, bottom: float) -> float | None:
    return float(top) / float(bottom) if bottom else None


def sales(orders: pd.DataFrame) -> dict:
    revenue, count = orders["revenue"].sum(), orders["sales"].sum()
    return {
        "revenue": revenue,
        "sales": count,
        "average_order": ratio(revenue, count),
        "units": orders["units"].sum(),
        "discounts": orders["discounts"].sum(),
    }


def payments(frame: pd.DataFrame) -> dict:
    return {
        "failure_rate": ratio(frame["failures"].sum(), frame["attempts"].sum()),
        "lost_orders": frame["lost_orders"].sum(),
        "lost_revenue": frame["lost_revenue"].sum(),
    }


def saved_by_cut(frame: pd.DataFrame, cut: float) -> tuple[float, float]:
    """Orders and revenue saved if each try were this much less likely to fail.

    An order with n failed tries is still lost only if all n would still fail.
    """
    chance = 1 - (1 - cut) ** frame["failed_attempts"].astype(float)
    return float((frame["lost_orders"] * chance).sum()), float((frame["lost_revenue"] * chance).sum())


def deliveries(frame: pd.DataFrame) -> dict:
    late, on_time = frame[frame["is_late"]], frame[~frame["is_late"]]
    return {
        "delivered": frame["delivered"].sum(),
        "late_rate": ratio(late["delivered"].sum(), frame["delivered"].sum()),
        "refund_rate_late": ratio(late["refunded"].sum(), late["delivered"].sum()),
        "refund_rate_on_time": ratio(on_time["refunded"].sum(), on_time["delivered"].sum()),
    }


def customers(purchases: pd.DataFrame) -> dict:
    buyers = purchases["customer_id"].nunique()
    first = purchases.groupby("customer_id").agg(first=("first_day", "min"), start=("day", "min"))
    new = int((pd.to_datetime(first["first"]) == first["start"]).sum())
    return {
        "buyers": buyers,
        "new": new,
        "returning_share": ratio(buyers - new, buyers),
        "revenue_per_buyer": ratio(purchases["revenue"].sum(), buyers),
    }


def products(frame: pd.DataFrame) -> dict:
    revenue = frame["item_revenue"].sum()
    profit = revenue - frame["item_cost"].sum() - frame["refunds"].sum()
    return {
        "item_revenue": revenue,
        "profit": profit,
        "margin": ratio(profit, revenue),
        "discounts": frame["discounts"].sum(),
        "refunds": frame["refunds"].sum(),
    }
