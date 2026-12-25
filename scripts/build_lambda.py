"""Zip the Lambda. The same code always gives the same bytes, so Terraform only redeploys real changes."""

import zipfile
from pathlib import Path

FILES = ("transform/__init__.py", "transform/bronze.py", "transform/handler.py")
TARGET = Path("build/transform.zip")


def build(target: Path = TARGET) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as bundle:
        for name in FILES:
            entry = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o644 << 16
            bundle.writestr(entry, Path(name).read_bytes())
    return target


if __name__ == "__main__":
    print(f"{build()} is ready")
