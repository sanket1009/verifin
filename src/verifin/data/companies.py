"""Build the companies table from the S&P 500 list."""

import duckdb


def load_companies(con: duckdb.DuckDBPyConnection, csv_path: str) -> None:
    """Create the companies table with one row per company (CIK).

    The S&P 500 list has one row per ticker. Companies with two share classes
    (Alphabet: GOOGL and GOOG) appear twice with the same CIK, so rows are
    grouped by CIK and the tickers are kept together as a list.
    """
    con.execute("""
        CREATE OR REPLACE TABLE companies (
            cik BIGINT PRIMARY KEY,
            name VARCHAR NOT NULL,
            tickers VARCHAR[] NOT NULL,
            sector VARCHAR,
            sub_industry VARCHAR
        )
    """)
    con.execute(
        """
        INSERT INTO companies
        SELECT
            CIK AS cik,
            regexp_replace(any_value(Security), ' \\(Class [A-Z]\\)$', '') AS name,
            list(Symbol ORDER BY Symbol) AS tickers,
            any_value("GICS Sector") AS sector,
            any_value("GICS Sub-Industry") AS sub_industry
        FROM read_csv(?, header = true)
        GROUP BY CIK
        """,
        [csv_path],
    )
