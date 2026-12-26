"""Take the dashboard and lineage screenshots with your installed Chrome. Starts and stops its own servers."""

import http.server
import os
import subprocess
import sys
import threading
import time
import urllib.request
from functools import partial
from pathlib import Path

from playwright.sync_api import sync_playwright

IMAGES = Path(os.environ.get("IMAGES", "docs/images"))
PORT, DOCS_PORT = 8599, 8598
WAIT = 180_000  # the first page on Athena runs every query
SHOTS = {
    "07-dashboard-overview.png": "",
    "08-dashboard-sales.png": "sales",
    "09-dashboard-customers.png": "customers",
    "10-dashboard-products.png": "products",
    "11-dashboard-payments.png": "payments",
    "12-dashboard-health.png": "health",
}


def wait_for(url: str) -> None:
    for _ in range(60):
        try:
            urllib.request.urlopen(url, timeout=2)
            return
        except OSError:
            time.sleep(0.5)
    sys.exit(f"{url} didn't start")


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def dashboard(browser) -> None:
    page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=1.5)
    for name, address in SHOTS.items():
        page.set_viewport_size({"width": 1440, "height": 1000})
        page.goto(f"http://localhost:{PORT}/{address}")
        page.wait_for_selector("[data-testid=stMetric]", timeout=WAIT)
        page.wait_for_selector("[data-testid=stStatusWidget]", state="detached", timeout=WAIT)
        # Streamlit scrolls inside the page, so make the window as tall as the content, once it stops growing
        height, before = 0, -1
        while height != before:
            before = height
            page.wait_for_timeout(1500)
            page.wait_for_function("!document.querySelector('[data-testid=stSpinner]')", timeout=WAIT)
            height = page.evaluate("document.querySelector('[data-testid=stMainBlockContainer]').scrollHeight")
            page.set_viewport_size({"width": 1440, "height": int(height) + 20})
        if page.locator("[data-testid=stException]").count():
            sys.exit(f"{address or 'overview'} shows an error")
        page.screenshot(path=IMAGES / name)
        print(f"  {name}")
    page.close()


def lineage(browser) -> None:
    page = browser.new_page(viewport={"width": 1800, "height": 1100}, device_scale_factor=1.5)
    page.goto(f"http://localhost:{DOCS_PORT}/index.html#!/overview?g_v=1")
    page.wait_for_selector("canvas", timeout=WAIT)
    page.wait_for_timeout(3000)
    page.screenshot(path=IMAGES / "06-dbt-lineage.png")
    print("  06-dbt-lineage.png")


def main() -> None:
    IMAGES.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, "-m", "streamlit", "run", "dashboard/app.py", "--server.port", str(PORT)]
    app = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    docs = http.server.ThreadingHTTPServer(("127.0.0.1", DOCS_PORT), partial(Quiet, directory="dbt/target"))
    threading.Thread(target=docs.serve_forever, daemon=True).start()
    try:
        wait_for(f"http://localhost:{PORT}/_stcore/health")
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome")
            dashboard(browser)
            lineage(browser)
            browser.close()
    finally:
        app.terminate()
        app.wait(timeout=10)
        docs.shutdown()


if __name__ == "__main__":
    main()
