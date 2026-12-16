#!/usr/bin/env -S uv run python
"""Run the strict-syntax Evidence sources against a local DuckDB file.

CI uses this on pull requests: the pipeline writes to `nf_core_stats_bot.duckdb`, and every
`sources/nfcore_db/strict_syntax_*.sql` must run against it and return rows. That proves the
tables the pipeline writes are the ones the dashboard reads, without touching MotherDuck.
"""

import sys
from pathlib import Path

import duckdb

REPO = Path(__file__).resolve().parents[2]
SOURCES = sorted((REPO / "sources" / "nfcore_db").glob("strict_syntax_*.sql"))


def main(database: str) -> int:
    # The sources start with `USE nf_core_stats_bot;`, which resolves because the file stem matches.
    failed = False
    for sql_file in SOURCES:
        conn = duckdb.connect(database, read_only=True)
        try:
            rows = conn.sql(sql_file.read_text()).fetchall()
        except duckdb.Error as exc:
            print(f"FAIL {sql_file.name}: {exc}")
            failed = True
            continue
        finally:
            conn.close()
        status = "ok  " if rows else "FAIL"
        failed |= not rows
        print(f"{status} {sql_file.name}: {len(rows)} rows")
    if not SOURCES:
        print("FAIL no strict_syntax_*.sql sources found")
        return 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "nf_core_stats_bot.duckdb"))
