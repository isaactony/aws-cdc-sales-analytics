"""python -m cloud <command>. Everything here talks to AWS and costs a little."""

import argparse
import os
import subprocess
import sys

from cloud import aws, pipeline


def dbt(*arguments: str) -> int:
    from pathlib import Path

    command = [str(Path(sys.executable).with_name("dbt")), *arguments]
    if arguments[0] == "build":  # unit tests use made-up rows, so they run on the laptop and in CI
        command += ["--exclude-resource-type", "unit_test"]
    command += ["--target", "aws", "--threads", "8", "--project-dir", "dbt", "--profiles-dir", "dbt"]
    return subprocess.run(command, env=os.environ | aws.dbt_env()).returncode


def main() -> None:
    parser = argparse.ArgumentParser(prog="cloud")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("tables", help="create the bronze tables").add_argument("--replace", action="store_true")
    commands.add_parser("reader", help="create the read-only DMS user")
    commands.add_parser("start", help="start DMS once Firehose is ready")
    commands.add_parser("load", help="wait for the full load and count rows at each hop")
    commands.add_parser("reconcile", help="compare every row in RDS with silver")
    commands.add_parser("trace", help="follow one update and one delete through every hop")
    commands.add_parser("latency", help="time marked commits to bronze and to gold")
    commands.add_parser("reliability", help="break it six ways and check the result")
    commands.add_parser("dbt", help="run dbt on Athena")
    commands.add_parser("run", help="run a command against RDS")
    args, rest = parser.parse_known_args(sys.argv[1:2])
    rest += sys.argv[2:]
    if args.command not in ("dbt", "run"):  # those two pass everything on, flags included
        args = parser.parse_args()

    if args.command == "tables":
        pipeline.create_tables(args.replace)
    elif args.command == "reader":
        pipeline.create_reader()
    elif args.command == "start":
        pipeline.start()
    elif args.command == "load":
        pipeline.wait_for_load()
    elif args.command == "dbt":
        sys.exit(dbt(*rest))
    elif args.command == "run":
        env = os.environ | aws.dbt_env() | {"DATABASE_URL": aws.database_url()}
        sys.exit(subprocess.run([sys.executable, *rest], env=env).returncode)
    elif args.command == "reconcile":
        from cloud import reconcile

        sys.exit(not reconcile.main())
    else:
        from cloud import experiments

        sys.exit(not getattr(experiments, args.command)())


if __name__ == "__main__":
    main()
