"""Build docs/analytics-report.md. Every number in the text comes from the queries, never from a person's typing."""

import json
import os
from pathlib import Path

import duckdb
import pandas as pd
import plotly.graph_objects as go

from dashboard import ui
from dashboard.views.customers import ACTIONS
from dashboard.views.payments import METHODS
from scripts.score_anomalies import not_covered, score

SQL, IMAGES, REPORT = Path("analytics/sql"), Path("docs/images/report"), Path("docs/analytics-report.md")
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def queries(conn) -> dict[str, pd.DataFrame]:
    result = {}
    for file in sorted(SQL.glob("*.sql")):
        frame = conn.execute(file.read_text()).df()
        for column in frame.select_dtypes("number"):
            frame[column] = frame[column].astype(float)
        result[file.stem] = frame
    return result


def bars(frame, name, value, show, height=300) -> go.Figure:
    return ui.style(ui.bars(frame, name, value, show), height)


def scenarios(q: dict[str, pd.DataFrame]) -> list[dict]:
    """Each one holds a title, question, chart, finding and action. Its number links it to the SQL files."""
    money, share, number = ui.kes, ui.percent, ui.count

    hours, days, categories = q["1_hours"], q["1_weekdays"], q["1_categories"]
    evening = hours.loc[hours["order_hour"].between(18, 21), "sales"].sum() / hours["sales"].sum()
    busy = days.sort_values("sales", ascending=False)
    top2 = categories["item_revenue"].head(2).sum() / categories["item_revenue"].sum()
    hour_chart = go.Figure(go.Bar(x=hours["order_hour"], y=hours["sales"], marker_color=ui.COLOURS["main"]))
    hour_chart.update_xaxes(tickvals=list(range(0, 24, 3)), ticktext=[f"{h}:00" for h in range(0, 24, 3)])

    funnel, methods = q["2_funnel"].iloc[0], q["2_methods"].assign(name=q["2_methods"]["method"].map(METHODS))
    worst, biggest = methods.loc[methods["failure_rate"].idxmax()], methods.iloc[0]

    retention, repeat = q["3_retention"], q["3_repeat"].iloc[0]
    month = retention.set_index("months_since_first")["retention"]
    curve = go.Figure(
        go.Scatter(
            x=retention["months_since_first"],
            y=retention["retention"],
            mode="lines+markers",
            line={"color": ui.COLOURS["main"], "width": 2},
            marker={"size": 8},
        )
    )
    curve.update_yaxes(tickformat=".0%", rangemode="tozero")
    curve.update_xaxes(title="Months since the first purchase", dtick=1, showgrid=False)

    segments = q["4_segments"].set_index("segment")
    total = segments["net_revenue"].sum()
    champions, slipping = segments.loc["Champions"], segments.loc["Big buyers slipping away"]

    profit = q["5_profit"]
    best, lowest = profit.iloc[0], profit.iloc[-1]
    overall = profit["profit"].sum() / profit["item_revenue"].sum()

    stock, missed = q["6_stock"], q["6_lost_orders"].iloc[0]
    out = stock[stock["risk"] == "Out of stock"]
    soon = stock[stock["risk"] == "Under a week"]

    regions, link = q["7_regions"], q["7_refunds"].iloc[0]
    slow, fast = regions.iloc[0], regions.iloc[-1]

    found = q["8_anomalies"]
    planted = json.loads(Path("data/planted_anomalies.json").read_text())["anomalies"]
    flagged = found[found["is_anomaly"]]
    marks = score([(d.date(), m) for d, m in zip(flagged["date_day"], flagged["metric"], strict=True)], planted)
    hits, truth = sum(m["found"] for m in marks.values()), sum(m["planted"] for m in marks.values())
    alarms = sum(len(m["false_alarms"]) for m in marks.values())
    orders = found[found["metric"] == "orders"]
    odd = orders[orders["is_anomaly"]]
    c = ui.COLOURS
    line = go.Figure()
    line.add_scatter(x=orders["date_day"], y=orders["actual"], mode="lines", name="Orders placed", line_color=c["main"])
    line.add_scatter(
        x=odd["date_day"],
        y=odd["actual"],
        mode="markers+text",
        name="Flagged",
        text=odd["date_day"].dt.strftime("%-d %b"),
        textposition=[
            "top center" if a > e else "bottom center" for a, e in zip(odd["actual"], odd["expected"], strict=True)
        ],
        marker={"size": 11, "color": c["critical"], "symbol": "diamond", "line": {"width": 2, "color": c["surface"]}},
    )
    line.update_yaxes(rangemode="tozero")
    line.update_xaxes(showgrid=False)

    what_if = q["9_what_if"].assign(name=q["9_what_if"]["method"].map(METHODS))
    saved, lost = what_if["revenue_saved"].sum(), what_if["lost_revenue"].sum()

    return [
        {
            "title": "When do people buy, and what?",
            "question": "Which hours, days and categories bring in the money?",
            "chart": ui.style(hour_chart, 300),
            "caption": "Paid orders by hour, Nairobi time",
            "finding": f"{share(evening)} of paid orders come between 18:00 and 22:00. "
            f"{WEEKDAYS[int(busy.iloc[0]['weekday_number']) - 1]} is the busiest day with {busy.iloc[0]['sales']:.0f} "
            f"paid orders on average, and {WEEKDAYS[int(busy.iloc[-1]['weekday_number']) - 1]} the quietest with "
            f"{busy.iloc[-1]['sales']:.0f}. The average order barely moves between days, from "
            f"{money(days['average_order'].min())} to {money(days['average_order'].max())}. "
            f"{' and '.join(categories['category'].head(2))} make up {share(top2)} of goods sold.",
            "action": "Put support staff, deliveries and stock checks where the orders are, on Friday and Saturday "
            "evenings. Aim promotions at quiet days, since they need more orders and not bigger ones.",
        },
        {
            "title": "Where do we lose people at checkout?",
            "question": "How many orders die at payment, by which method, and what are they worth?",
            "chart": bars(methods, "name", "lost_revenue", money, 240),
            "caption": "Revenue lost to failed payments, KES, by the method of the last try",
            "finding": f"{share(funnel['paid'] / funnel['placed'])} of orders placed get paid. Failed payments lost "
            f"{number(methods['lost_orders'].sum())} orders worth {money(methods['lost_revenue'].sum())}. "
            f"{worst['name']} fails most often, at {share(worst['failure_rate'])} of tries. "
            f"{biggest['name']} loses the most money, {money(biggest['lost_revenue'])}, because it carries "
            f"{share(biggest['attempts'] / methods['attempts'].sum())} of all tries.",
            "action": f"Fix {worst['name']} first, because each try there is about "
            f"{worst['failure_rate'] / biggest['failure_rate']:.0f} times as likely to fail. Offer another method "
            "straight after a failure.",
        },
        {
            "title": "Do customers come back?",
            "question": "What share of first-time buyers buy again, and how fast does that fade?",
            "chart": ui.style(curve, 300),
            "caption": "Share of first-time buyers who bought again in each later month",
            "finding": f"{share(month[1])} of new buyers buy again the month after their first order. By month 6 it is "
            f"{share(month[6])} and by month 12 {share(month[12])}. Over all history "
            f"{share(repeat['repeat_buyers'] / repeat['buyers'])} of {number(repeat['buyers'])} buyers bought more "
            "than once. Buyers from the first month are left out, because some had surely bought before our history "
            "starts.",
            "action": "Spend on the second order in the first month, when a customer is most likely to say yes.",
        },
        {
            "title": "Which customers matter most?",
            "question": "How do recency, frequency and money split the customer base?",
            "chart": bars(q["4_segments"], "segment", "net_revenue", money),
            "caption": "Net revenue by segment, KES",
            "finding": f"Champions are {share(champions['customers'] / segments['customers'].sum())} of buyers and "
            f"{share(champions['net_revenue'] / total)} of net revenue. Another {number(slipping['customers'])} big "
            f"buyers, worth {money(slipping['net_revenue'])} so far, last ordered "
            f"{slipping['days_since_last_order']:.0f} days ago on average.",
            "action": f"{ACTIONS['Big buyers slipping away']}. A list of {number(slipping['customers'])} people is "
            "short enough to work through.",
        },
        {
            "title": "What do we really earn on each product?",
            "question": "Which categories make money once discounts and refunds are taken off?",
            "chart": bars(profit, "category", "margin", share),
            "caption": "Profit as a share of goods sold, after discounts, cost and refunds",
            "finding": f"Goods earn {money(profit['profit'].sum())}, a margin of {share(overall)}. Discounts cost "
            f"{money(profit['discounts'].sum())} and refunds {money(profit['refunds'].sum())}. {best['category']} "
            f"keeps {share(best['margin'])} and {lowest['category']} only {share(lowest['margin'])}. "
            f"{number(profit['losing_products'].sum())} product lost money overall.",
            "action": "Stop blanket discounts on groceries and electronics, where there is little margin to give away. "
            "Refunds are counted as a full loss of the goods, so check how many come back fit to sell.",
        },
        {
            "title": "What is about to run out?",
            "question": "Which products are out of stock or close to it, and what does that cost?",
            "chart": bars(out, "product_name", "estimated_lost_sales", money, 360),
            "caption": "Estimated sales lost since each product ran out, KES",
            "finding": f"{len(out)} products are out of stock and {len(soon)} more will run out within a week. The "
            f"empty shelves have cost about {money(out['estimated_lost_sales'].sum())} so far, a low estimate because "
            f"the sales pace includes the empty days. {number(missed['orders'])} orders worth "
            f"{money(missed['value'])} have been cancelled for lack of stock over the whole period.",
            "action": f"Reorder {out.iloc[0]['product_name']} and {out.iloc[1]['product_name']} today. They make up "
            f"{share(out['estimated_lost_sales'].head(2).sum() / out['estimated_lost_sales'].sum())} of the loss.",
        },
        {
            "title": "Do late deliveries cost us refunds?",
            "question": "Where are deliveries late, and are late orders refunded more often?",
            "chart": bars(regions, "region", "late_rate", share),
            "caption": "Share of deliveries after the promised time",
            "finding": f"{share(slow['late_rate'])} of deliveries to {slow['region']} are late, against "
            f"{share(fast['late_rate'])} in {fast['region']}. Late orders are refunded {share(link['late_refunded'])} "
            f"of the time and on-time ones {share(link['on_time_refunded'])}. This is a link, not proof of a cause. "
            "In this invented shop the generator built it in.",
            "action": f"Promise a later date in {slow['region']} until the carriers improve. A promise we keep costs "
            "less than a refund.",
        },
        {
            "title": "Which days were not normal?",
            "question": "Can we spot odd days in orders, refunds and payment failures using only the days before them?",
            "chart": ui.style(line, 340),
            "caption": "Orders placed a day, with flagged days marked",
            "finding": f"The detector found {hits} of the {truth} planted anomalies it looks for, with {alarms} false "
            f"alarms over {number(orders.shape[0])} days. It doesn't look for "
            f"{' or '.join(k.replace('_', ' ') for k in not_covered(planted))}. Its rules were improved after seeing "
            "its mistakes on this same data, so expect it to do worse on new data. Black Friday is left out through "
            "the calendar.",
            "action": "Send these alerts to a person each morning. Add a price check at the source, which would stop a "
            "wrong price before anybody buys at it.",
        },
        {
            "title": "What if payments failed 20% less often?",
            "question": "How much revenue would a 20% cut in the failure rate bring back?",
            "chart": bars(what_if, "name", "revenue_saved", money, 240),
            "caption": "Estimated revenue saved, KES",
            "finding": f"About {number(what_if['orders_saved'].sum())} orders worth {money(saved)}, which is "
            f"{share(saved / lost)} of what failures cost us. It is a little over 20% because some customers failed "
            "more than once, and any one of those tries could have worked. It assumes tries fail independently, which "
            "is generous. A card with no money on it will fail again.",
            "action": f"Use {money(saved)} over 18 months as the ceiling when judging the price of a payment fix. "
            f"{what_if.iloc[0]['name']} and {what_if.iloc[1]['name']} hold "
            f"{share(what_if['revenue_saved'].head(2).sum() / saved)} of it.",
        },
    ]


def write(found: list[dict]) -> str:
    text = [
        "# Analytics report",
        "",
        "**Local results.** The shop is invented, and these numbers come from the fixed backfill, 25 June 2025 to "
        "24 December 2026. Anybody who runs `make backfill load dbt report` gets the same ones. They show that the "
        "pipeline and the models work. They say nothing about a real market.",
        "",
        "Revenue means money charged for paid orders, delivery included. Money is in Kenyan shillings.",
    ]
    for number, s in enumerate(found, 1):
        text += ["", f"## {number}. {s['title']}", "", f"**Question.** {s['question']}", ""]
        text += [f"![{s['caption']}](images/report/{number}.png)", "", f"*{s['caption']}*", ""]
        text += [
            f"**Finding.** {s['finding']}",
            "",
            f"**What to do.** {s['action']}",
            "",
            "<details><summary>SQL</summary>",
        ]
        for file in sorted(SQL.glob(f"{number}_*.sql")):
            text += ["", "```sql", file.read_text().strip(), "```"]
        text += ["", "</details>"]
    return "\n".join(text) + "\n"


def draw(found: list[dict]) -> None:
    from playwright.sync_api import sync_playwright

    IMAGES.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 900, "height": 500}, device_scale_factor=2)
        for number, s in enumerate(found, 1):
            s["chart"].update_layout(paper_bgcolor="#ffffff", width=900)
            page.set_content(s["chart"].to_html(include_plotlyjs=True, config={"displayModeBar": False}))
            page.wait_for_selector(".main-svg")
            page.locator(".plotly-graph-div").screenshot(path=IMAGES / f"{number}.png")
        browser.close()


def main() -> None:
    with duckdb.connect(os.environ.get("DUCKDB_PATH", "data/warehouse.duckdb"), read_only=True) as conn:
        found = scenarios(queries(conn))
    draw(found)
    REPORT.write_text(write(found))
    print(f"{len(found)} scenarios written to {REPORT}")


if __name__ == "__main__":
    main()
