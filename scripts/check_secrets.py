"""Stop the commit if a tracked file holds a key, an account ID, a public IP or a file that should stay private."""

import ipaddress
import re
import subprocess
import sys
from pathlib import Path

PATTERNS = {
    "AWS access key": re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    "AWS secret key": re.compile(r"(?i)secret_access_key\W{1,5}[A-Za-z0-9/+]{40}"),
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    # Not inside a hash, and not a phone number with its plus sign
    "AWS account ID": re.compile(r"(?<![\da-f.+])(?!123456789012|0{12})\d{12}(?![\da-f.])"),
}
IP = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
PRIVATE_FILES = re.compile(r"(\.tfstate|\.tfvars$|\.tfplan$|(^|/)\.env$|\.pem$)")
SKIP = {"uv.lock", ".terraform.lock.hcl"}  # long checksums, where any run of digits can appear


def problems(name: str, text: str) -> list[str]:
    found = [f"{name}: {what}" for what, pattern in PATTERNS.items() if pattern.search(text)]
    for match in IP.findall(text):
        try:
            if ipaddress.ip_address(match).is_global:
                found.append(f"{name}: public IP address")
        except ValueError:
            continue
    return found


def main() -> None:
    listed = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard"], capture_output=True, text=True, check=True
    )
    found = []
    for name in listed.stdout.splitlines():
        if PRIVATE_FILES.search(name):
            found.append(f"{name}: this file should never be committed")
        path = Path(name)
        if path.name in SKIP or not path.is_file():
            continue
        try:
            found += problems(name, path.read_text())
        except UnicodeDecodeError:
            continue
    print("\n".join(found) or "No secrets, account IDs or public IPs found")
    sys.exit(bool(found))


if __name__ == "__main__":
    main()
