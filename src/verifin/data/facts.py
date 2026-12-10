"""Build the facts table from the SEC num.txt files."""

import duckdb


def load_facts(con: duckdb.DuckDBPyConnection, quarter_dirs: list[str]) -> None:
    """Create the facts table: annual financial data from SEC filings.

    Reads num.txt from every quarter folder given. The filings table must
    already exist, because only facts from filings in it are kept.
    """

    con.execute("""
        CREATE OR REPLACE TABLE facts (
            adsh VARCHAR NOT NULL,
            tag VARCHAR NOT NULL,
            version VARCHAR NOT NULL,
            ddate DATE NOT NULL,
            qtrs INTEGER NOT NULL,
            segments VARCHAR,
            coreg VARCHAR,
            value DECIMAL(28, 4),
            uom VARCHAR NOT NULL
        )
    """)
