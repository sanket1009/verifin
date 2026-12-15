"""Create the annual_values view: one number per company, tag and period."""

import duckdb


def create_annual_values(con: duckdb.DuckDBPyConnection) -> None:
    """Create the annual_values view on top of facts, filings and tags.

    A 10-K repeats earlier years, so the same number usually appears in several
    filings. The view keeps one row per company, tag, period end date and qtrs:

    - only company totals (segments and coreg empty) with a value, and only
      full-year values (qtrs = 4) or balances on a date (qtrs = 0)
    - copies are grouped by company_cik, so a company's old and new CIK count
      as one company
    - the copy from the newest filing wins (latest filed date, then highest adsh)
    - restated is true when an older copy differs from the winner by more than
      one unit of the less precise of the two (a value ending in six zeros was
      reported to the nearest million, so it may differ by up to a million from
      rounding alone)
    - fiscal_year is the calendar year the period ends in; the SEC's own fy label
      is not used because it is inconsistent for non-December year-ends
    """
    con.execute("""
        CREATE OR REPLACE VIEW annual_values AS
        WITH copies AS (
            SELECT
                f.company_cik,
                n.tag,
                n.ddate AS period_end,
                n.qtrs,
                n.value,
                n.adsh,
                f.filed,
                CASE
                    WHEN t.datatype = 'perShare' AND n.value % 0.01 = 0 THEN 0.01
                    WHEN t.datatype = 'perShare' AND n.value % 0.001 = 0 THEN 0.001
                    WHEN t.datatype = 'perShare' THEN 0.0001
                    WHEN n.value % 1000000 = 0 THEN 1000000
                    WHEN n.value % 100000 = 0 THEN 100000
                    WHEN n.value % 10000 = 0 THEN 10000
                    WHEN n.value % 1000 = 0 THEN 1000
                    WHEN n.value % 100 = 0 THEN 100
                    WHEN n.value % 10 = 0 THEN 10
                    WHEN n.value % 1 = 0 THEN 1
                    ELSE 0.0001
                END AS precision
            FROM facts AS n
            JOIN filings AS f ON n.adsh = f.adsh
            JOIN tags AS t ON n.tag = t.tag AND n.version = t.version
            WHERE n.segments IS NULL
                AND n.coreg IS NULL
                AND n.value IS NOT NULL
                AND n.qtrs IN (0, 4)
        ),
        compared AS (
            SELECT
                *,
                first_value(value) OVER newest_first AS newest_value,
                first_value(precision) OVER newest_first AS newest_precision
            FROM copies
            WINDOW newest_first AS (
                PARTITION BY company_cik, tag, period_end, qtrs
                ORDER BY filed DESC, adsh DESC
            )
        )
        SELECT
            company_cik,
            tag,
            period_end,
            qtrs,
            year(period_end) AS fiscal_year,
            month(period_end) AS year_end_month,
            value,
            adsh,
            filed,
            count(*) OVER same_number AS copies,
            first_value(value) OVER (same_number ORDER BY filed, adsh) AS first_value,
            bool_or(abs(value - newest_value) > greatest(precision, newest_precision))
                OVER same_number AS restated
        FROM compared
        WINDOW same_number AS (PARTITION BY company_cik, tag, period_end, qtrs)
        QUALIFY row_number() OVER (same_number ORDER BY filed DESC, adsh DESC) = 1
    """)
