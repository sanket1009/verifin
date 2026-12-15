"""Build data/verifin.duckdb from the SEC files, check it, then publish it.

Run from the project root:
    uv run python scripts/build_db.py
"""

import os
import sys
from pathlib import Path

import duckdb

from verifin.data.build import TABLES, build_database, find_problems

DB_PATH = "data/verifin.duckdb"
STAGING_PATH = "data/verifin.building.duckdb"
CSV_PATH = "reference/sp500_constituents_2026-12-08.csv"
PREDECESSORS_PATH = "reference/cik_predecessors.csv"
QUARTER_DIRS = sorted(str(path) for path in Path("data/raw").glob("20??q?"))

print(f"Building from {len(QUARTER_DIRS)} quarters: {QUARTER_DIRS[0]} to {QUARTER_DIRS[-1]}")

build_database(STAGING_PATH, CSV_PATH, PREDECESSORS_PATH, QUARTER_DIRS)

with duckdb.connect(STAGING_PATH) as con:
    for table in TABLES:
        count = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        print(f"{table}: {count:,} rows")
    count = con.execute("SELECT count(*) FROM annual_values").fetchone()[0]
    print(f"annual_values (view): {count:,} rows")
    problems = find_problems(con)

if problems:
    print("Checks failed. The old database was not changed")
    for problem in problems:
        print(f"  - {problem}")
    print(f"The failed build is in {STAGING_PATH}")
    sys.exit(1)

os.replace(STAGING_PATH, DB_PATH)
print(f"Checks passed. Built {DB_PATH} successfully.")
