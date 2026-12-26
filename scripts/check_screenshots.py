"""List the screenshots that docs/SCREENSHOTS.md asks for and that are not in docs/images yet."""

import re
import sys
from pathlib import Path


def wanted(text: str) -> list[str]:
    return re.findall(r"^\| \d+ \| `([^`]+\.(?:png|gif))`", text, re.M)


def main() -> None:
    names = wanted(Path("docs/SCREENSHOTS.md").read_text())
    missing = [name for name in names if not (Path("docs/images") / name).exists()]
    print(f"{len(names) - len(missing)} of {len(names)} screenshots are here")
    for name in missing:
        print(f"  missing  {name}")
    sys.exit(bool(missing))


if __name__ == "__main__":
    main()
