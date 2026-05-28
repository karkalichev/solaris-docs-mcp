from __future__ import annotations

import argparse
import pathlib
import sys

import psycopg

from solaris_mcp.config import get_settings


def _migrations_dir() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parent / "migrations"


def _apply_sql(conn: psycopg.Connection, sql: str) -> None:
    with conn.cursor() as cur:
        cur.execute(sql)


def migrate() -> None:
    settings = get_settings()
    migrations = sorted(_migrations_dir().glob("*.sql"))
    if not migrations:
        raise RuntimeError("No migrations found.")

    with psycopg.connect(settings.database_url, autocommit=True) as conn:
        for path in migrations:
            sql = path.read_text(encoding="utf-8")
            _apply_sql(conn, sql)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="solaris-db")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate", help="Apply SQL migrations.")

    args = parser.parse_args(argv)
    if args.cmd == "migrate":
        migrate()
        return

    print(f"Unknown command: {args.cmd}", file=sys.stderr)
    raise SystemExit(2)


if __name__ == "__main__":
    main()

