"""Build the cik_predecessors table from the hand-checked mapping file."""

import duckdb


def load_cik_predecessors(con: duckdb.DuckDBPyConnection, csv_path: str) -> None:
    """Create the cik_predecessors table: old CIKs whose filings belong to a company today.

    Some companies moved under a new legal parent with a new CIK (ExxonMobil in
    2026, for example), so their older 10-Ks are filed under the old CIK. Each row
    maps an old CIK to today's CIK in the companies table. first_fy and last_fy,
    when set, limit the mapping to those fiscal years (used when the old company
    kept filing as a subsidiary). The companies table must already exist: every
    mapped cik has to be a company in it.
    """
    con.execute("""
        CREATE OR REPLACE TABLE cik_predecessors (
            old_cik BIGINT PRIMARY KEY,
            cik BIGINT NOT NULL REFERENCES companies (cik),
            first_fy INTEGER,
            last_fy INTEGER,
            note VARCHAR NOT NULL
        )
    """)
    con.execute(
        """
        INSERT INTO cik_predecessors
        SELECT old_cik, cik, first_fy, last_fy, note
        FROM read_csv(?, header = true)
        """,
        [csv_path],
    )
