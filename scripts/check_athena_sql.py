"""Compile every model for Athena and parse the SQL. Needs no AWS account, and proves syntax only, not results."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import sqlglot

DUCKDB_ONLY = ("json_extract_string", "make_timestamp", "isodow", "generate_series", "quantile_cont")


def compiled(mode: str) -> list[dict]:
    fake = {"AWS_ACCESS_KEY_ID": "none", "AWS_SECRET_ACCESS_KEY": "none", "AWS_EC2_METADATA_DISABLED": "true"}
    with tempfile.TemporaryDirectory() as folder:
        command = [str(Path(sys.executable).with_name("dbt")), "--no-use-colors", "compile", "--target", "aws"]
        command += ["--no-populate-cache", "--no-introspect", "--vars", json.dumps({"offline": mode})]
        command += ["--project-dir", "dbt", "--profiles-dir", "dbt"]
        env = {k: v for k, v in os.environ.items() if k != "AWS_PROFILE"}
        env |= fake | {"DBT_TARGET_PATH": folder, "DBT_LOG_PATH": folder}
        result = subprocess.run(command, env=env, capture_output=True, text=True)
        if result.returncode:
            sys.exit(result.stdout[-3000:] + result.stderr[-2000:])
        nodes = json.loads((Path(folder) / "manifest.json").read_text())["nodes"].values()
        return [node for node in nodes if node.get("compiled_code")]


def main() -> None:
    checked, problems = 0, []
    for mode in ("full", "incremental"):
        for node in compiled(mode):
            checked += 1
            name, sql = f"{node['name']} ({mode})", node["compiled_code"]
            try:
                sqlglot.parse_one(sql, dialect="athena", error_level=sqlglot.ErrorLevel.RAISE)
            except sqlglot.errors.SqlglotError as error:
                problems.append(f"{name}: {error}")
            problems += [f"{name}: {word} only exists in DuckDB" for word in DUCKDB_ONLY if word in sql]
    print("\n".join(problems) or f"{checked} Athena queries compile and parse")
    sys.exit(bool(problems))


if __name__ == "__main__":
    main()
