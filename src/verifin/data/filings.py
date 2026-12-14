"""Build the filings table from the SEC sub.txt files."""

import duckdb

ANNUAL_FORMS = ("10-K", "10-K/A")


def load_filings(con: duckdb.DuckDBPyConnection, quarter_dirs: list[str]) -> None:
    """Create the filings table: annual reports (10-K, 10-K/A) of S&P 500 companies.

    Reads sub.txt from every quarter folder given. The companies table must
    already exist, because only filings by companies in it are kept.
    """
    sub_paths = [f"{quarter_dir}/sub.txt" for quarter_dir in quarter_dirs]

    con.execute("""
        CREATE OR REPLACE TABLE filings (
            adsh VARCHAR PRIMARY KEY,
            cik BIGINT NOT NULL,
            form VARCHAR NOT NULL,
            fy INTEGER,
            fp VARCHAR,
            fye VARCHAR,
            period DATE NOT NULL,
            filed DATE NOT NULL,
            prevrpt BOOLEAN NOT NULL
        )
    """)
    con.execute(
        """
        INSERT INTO filings
        SELECT
            s.adsh,
            CAST(s.cik AS BIGINT),
            s.form,
            TRY_CAST(s.fy AS INTEGER),
            s.fp,
            s.fye,
            CAST(strptime(s.period, '%Y%m%d') AS DATE),
            CAST(strptime(s.filed, '%Y%m%d') AS DATE),
            s.prevrpt = '1'
        FROM read_csv(
            ?, delim = '\t', header = true, quote = '"', escape = '"', all_varchar = true
        ) AS s
        WHERE s.form IN ?
          AND CAST(s.cik AS BIGINT) IN (SELECT cik FROM companies)
        """,
        [sub_paths, list(ANNUAL_FORMS)],
    )
