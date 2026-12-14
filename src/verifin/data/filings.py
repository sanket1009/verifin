"""Build the filings table from the SEC sub.txt files."""

import duckdb

ANNUAL_FORMS = ("10-K", "10-K/A")


def load_filings(con: duckdb.DuckDBPyConnection, quarter_dirs: list[str]) -> None:
    """Create the filings table: annual reports (10-K, 10-K/A) of S&P 500 companies.

    Reads sub.txt from every quarter folder given. A filing is kept when its filer
    is a company in the companies table, or an old CIK in cik_predecessors (within
    first_fy and last_fy when those are set). cik is the filer as published;
    company_cik is the company in the companies table that the filing belongs to.
    The companies and cik_predecessors tables must already exist.
    """
    sub_paths = [f"{quarter_dir}/sub.txt" for quarter_dir in quarter_dirs]

    con.execute("""
        CREATE OR REPLACE TABLE filings (
            adsh VARCHAR PRIMARY KEY,
            cik BIGINT NOT NULL,
            company_cik BIGINT NOT NULL,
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
            o.company_cik,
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
        JOIN (
            SELECT cik AS filer_cik, cik AS company_cik, NULL AS first_fy, NULL AS last_fy
            FROM companies
            UNION ALL
            SELECT old_cik, cik, first_fy, last_fy
            FROM cik_predecessors
        ) AS o
            ON CAST(s.cik AS BIGINT) = o.filer_cik
            AND (o.first_fy IS NULL OR TRY_CAST(s.fy AS INTEGER) >= o.first_fy)
            AND (o.last_fy IS NULL OR TRY_CAST(s.fy AS INTEGER) <= o.last_fy)
        WHERE s.form IN ?
        """,
        [sub_paths, list(ANNUAL_FORMS)],
    )
