"""streamlit run dashboard/app.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st

from dashboard import filters
from dashboard.data import SOURCE, WarehouseNotReady, load
from dashboard.views import customers, health, overview, payments, products, sales

# title: (address, icon, page, filters it can use)
PAGES = {
    "Executive Overview": ("overview", ":material/dashboard:", overview, ("region", "channel")),
    "Sales": ("sales", ":material/trending_up:", sales, ("region", "channel")),
    "Customers": ("customers", ":material/group:", customers, ("region", "channel")),
    "Products and Inventory": ("products", ":material/inventory_2:", products, ("category",)),
    "Payments and Delivery": ("payments", ":material/local_shipping:", payments, ("region", "channel")),
    "Pipeline Health": ("health", ":material/monitor_heart:", health, None),
}


def draw(title: str) -> None:
    _, _, page, uses = PAGES[title]
    st.title(title)
    try:
        if uses is None:
            page.render()
            return
        source = load("products") if "category" in uses else load("orders")
        cut = filters.row(load("days"), {name: sorted(source[name].dropna().unique()) for name in uses})
        page.render(cut)
    except WarehouseNotReady as problem:
        st.info(str(problem), icon=":material/hourglass_empty:")


def main() -> None:
    st.set_page_config(page_title="Shop analytics", page_icon=":material/storefront:", layout="wide")
    # Room for a full amount in each tile, and less empty space on top
    st.html(
        "<style>[data-testid=stMetricValue]{font-size:1.6rem}"
        "[data-testid=stMainBlockContainer]{padding-top:3rem}</style>"
    )
    filters.remember()
    pages = [
        st.Page(
            lambda title=title: draw(title), title=title, icon=icon, url_path=address, default=address == "overview"
        )
        for title, (address, icon, _, _) in PAGES.items()
    ]
    chosen = st.navigation(pages)
    st.sidebar.caption(f"{SOURCE}. The shop and its customers are invented. Money is in Kenyan shillings (KES).")
    chosen.run()


if __name__ == "__main__":
    main()
