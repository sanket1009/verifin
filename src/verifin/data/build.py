"""Build the Verifin database from the SEC files"""

import datetime
from decimal import Decimal
from pathlib import Path

import duckdb

from verifin.data.companies import load_companies
from verifin.data.facts import load_facts
from verifin.data.filings import load_filings
from verifin.data.line_items import load_line_items
from verifin.data.predecessors import load_cik_predecessors
from verifin.data.tags import load_tags

TABLES = ("companies", "filings", "facts", "tags", "line_items")

ALPHABET_10K = "0001652044-25-000014"
ALPHABET_NET_INCOME = [
    (datetime.date(2022, 12, 31), Decimal("59972000000.0000")),
    (datetime.date(2023, 12, 31), Decimal("73795000000.0000")),
    (datetime.date(2024, 12, 31), Decimal("100118000000.0000")),
]


def build_database(
    db_path: str, csv_path: str, predecessors_path: str, quarter_dirs: list[str]
) -> None:
    """Build the Verifin database from the SEC files.

    Always starts fresh: if a file already exists at db_path, it is deleted
    and the database is built again from scratch. Companies, cik_predecessors and
    filings load first, because filings needs the first two and facts, tags and
    line_items keep only rows from filings.

    Args:
        db_path: Path to the DuckDB database file to create.
        csv_path: Path to the CSV file of S&P 500 companies.
        predecessors_path: Path to the CSV file mapping old CIKs to today's companies.
        quarter_dirs: Paths to the quarter folders of SEC files.
    """

    Path(db_path).unlink(missing_ok=True)

    with duckdb.connect(db_path) as con:
        load_companies(con, csv_path)
        load_cik_predecessors(con, predecessors_path)
        load_filings(con, quarter_dirs)
        load_tags(con, quarter_dirs)
        load_line_items(con, quarter_dirs)
        load_facts(con, quarter_dirs)


def find_problems(con: duckdb.DuckDBPyConnection) -> list[str]:
    """Check the built database and return a list of problems found.

    Checks that no table is empty, that facts has no duplicate rows, and that
    Alphabet's FY2024 10-K gives the known net income for 2022 to 2024.
    An empty list means every check passed.
    """

    problems = []

    for table in TABLES:
        count = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
        if count == 0:
            problems.append(f"{table} is empty")

    duplicates = con.execute("""
        SELECT count(*) - (SELECT count(*) FROM (SELECT DISTINCT * FROM facts))
        FROM facts
    """).fetchone()[0]
    if duplicates > 0:
        problems.append(f"facts has {duplicates} duplicate rows")

    net_income = con.execute(
        """
        SELECT ddate, value
        FROM facts
        WHERE adsh = ? AND tag = 'NetIncomeLoss' AND segments IS NULL AND coreg IS NULL
        ORDER BY ddate
        """,
        [ALPHABET_10K],
    ).fetchall()
    if net_income != ALPHABET_NET_INCOME:
        problems.append(f"Alphabet net income: expected {ALPHABET_NET_INCOME}, got {net_income}")

    return problems
