"""Draw the saved output of a real command as a terminal image.

    make test 2>&1 | tee test.log
    uv run --group screenshots python -m scripts.capture_terminal 03-phase1-tests.png "make test" test.log --last 12

It only leaves lines out, marked with "...". It never changes the lines it shows, apart from
the home folder and 12-digit account IDs.
"""

import argparse
import html
import os
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

COLOURS = {"1": "bold", "31": "red", "32": "green", "33": "yellow", "36": "cyan"}
STYLE = """
body { margin: 0; background: #1b1f24; display: inline-block; }
pre { margin: 0; padding: 22px 28px; color: #d7dce2; font: 14px/1.5 Menlo, monospace; }
.bold { font-weight: 700 } .red { color: #ff7b72 } .green { color: #7ee787 }
.yellow { color: #e3b341 } .cyan { color: #76e3ea } .cut { color: #8b949e }
"""


def hide(text: str) -> str:
    text = text.replace(str(Path.home()), "~")
    return re.sub(r"(?<![\w.-])\d{12}(?![\w.-])", "XXXXXXXXXXXX", text)


def shorten(lines: list[str], last: int | None, only: str | None) -> list[str]:
    if only:
        lines = [line for line in lines if re.search(only, line)]
    if last and len(lines) > last:
        lines = ["...", *lines[-last:]]
    return lines


def to_html(text: str) -> str:
    """Keep the colours the command printed."""
    out, is_open = [], False
    for part in re.split(r"(\x1b\[[0-9;]*m)", text):
        code = re.fullmatch(r"\x1b\[([0-9;]*)m", part)
        if not code:
            out.append(html.escape(part))
            continue
        out.append("</span>" * is_open)
        names = [COLOURS[number] for number in code[1].split(";") if number in COLOURS]
        is_open = bool(names)
        out.append(f'<span class="{" ".join(names)}">' if names else "")
    return "".join(out) + "</span>" * is_open


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("image")
    parser.add_argument("command", help="the command that made the output")
    parser.add_argument("log", type=Path)
    parser.add_argument("--last", type=int, help="show only the last lines")
    parser.add_argument("--only", help="show only the lines that match this pattern")
    args = parser.parse_args()

    lines = shorten(hide(args.log.read_text()).rstrip().splitlines(), args.last, args.only)
    if not lines:
        sys.exit(f"{args.log} has nothing to show")
    body = to_html("\n".join(lines))
    page_html = f"<style>{STYLE}</style><pre>$ {html.escape(args.command)}\n{body}</pre>"
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1400, "height": 200}, device_scale_factor=2)
        page.set_content(page_html)
        folder = Path(os.environ.get("IMAGES", "docs/images"))
        page.locator("body").screenshot(path=folder / args.image)
        browser.close()


if __name__ == "__main__":
    main()
