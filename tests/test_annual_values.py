import datetime
from decimal import Decimal

import duckdb

from verifin.data.annual_values import create_annual_values

# Three yearly 10-Ks of one company (CIK 1), plus one older 10-K filed under a
# predecessor CIK (34088) that belongs to the same company today.
FILINGS = [
    # adsh, cik, company_cik, filed
    ("F2023", 1, 1, "2023-02-01"),
    ("F2024", 1, 1, "2024-02-01"),
    ("F2025", 1, 1, "2025-02-01"),
    ("OLD", 34088, 1, "2022-02-01"),
]

TAGS = [
    ("NetIncomeLoss", "monetary"),
    ("Assets", "monetary"),
    ("EarningsPerShareBasic", "perShare"),
]

FACTS = [
    # adsh, tag, ddate, qtrs, segments, value
    # 1. Restated: 4,201M as first reported, 4,418M in the two later 10-Ks
    ("F2023", "NetIncomeLoss", "2022-12-31", 4, None, "4201000000"),
    ("F2024", "NetIncomeLoss", "2022-12-31", 4, None, "4418000000"),
    ("F2025", "NetIncomeLoss", "2022-12-31", 4, None, "4418000000"),
    # 2. Rounding only: reported in thousands, later in millions
    ("OLD", "NetIncomeLoss", "2021-12-31", 4, None, "2951458000"),
    ("F2023", "NetIncomeLoss", "2021-12-31", 4, None, "2951000000"),
    # 3. Per share: 8.043 rounded to 8.04 is not a restatement
    ("F2023", "EarningsPerShareBasic", "2022-12-31", 4, None, "8.043"),
    ("F2024", "EarningsPerShareBasic", "2022-12-31", 4, None, "8.04"),
    # 4. Per share: 4.12 changed to 4.20 is a restatement
    ("F2023", "EarningsPerShareBasic", "2021-12-31", 4, None, "4.12"),
    ("F2024", "EarningsPerShareBasic", "2021-12-31", 4, None, "4.20"),
    # 5. A balance on a January year-end, reported once
    ("F2025", "Assets", "2025-01-31", 0, None, "450000000000"),
    # 6. Left out: a segment, a quarter, an empty value
    ("F2025", "NetIncomeLoss", "2024-12-31", 4, "BusinessSegments=Cloud;", "43000000000"),
    ("F2025", "NetIncomeLoss", "2024-12-31", 1, None, "30000000000"),
    ("F2025", "Assets", "2024-12-31", 0, None, None),
]


def build():
    con = duckdb.connect()
    con.execute("CREATE TABLE filings (adsh VARCHAR, cik BIGINT, company_cik BIGINT, filed DATE)")
    con.executemany("INSERT INTO filings VALUES (?, ?, ?, ?)", FILINGS)
    con.execute("CREATE TABLE tags (tag VARCHAR, version VARCHAR, datatype VARCHAR)")
    con.executemany("INSERT INTO tags VALUES (?, 'us-gaap/2024', ?)", TAGS)
    con.execute(
        "CREATE TABLE facts (adsh VARCHAR, tag VARCHAR, version VARCHAR, ddate DATE, "
        "qtrs INTEGER, segments VARCHAR, coreg VARCHAR, value DECIMAL(28, 4))"
    )
    con.executemany("INSERT INTO facts VALUES (?, ?, 'us-gaap/2024', ?, ?, ?, NULL, ?)", FACTS)
    create_annual_values(con)
    return con


def row(con, tag, period_end):
    return con.execute(
        "SELECT value, adsh, copies, first_value, restated FROM annual_values "
        "WHERE tag = ? AND period_end = ?",
        [tag, period_end],
    ).fetchone()


def test_newest_copy_wins_and_restatement_is_flagged():
    con = build()
    assert row(con, "NetIncomeLoss", "2022-12-31") == (
        Decimal("4418000000.0000"),
        "F2025",
        3,
        Decimal("4201000000.0000"),
        True,
    )


def test_rounding_is_not_a_restatement_and_old_cik_counts_as_same_company():
    con = build()
    assert row(con, "NetIncomeLoss", "2021-12-31") == (
        Decimal("2951000000.0000"),
        "F2023",
        2,
        Decimal("2951458000.0000"),
        False,
    )


def test_per_share_rounding_and_restatement():
    con = build()
    assert row(con, "EarningsPerShareBasic", "2022-12-31")[4] is False
    assert row(con, "EarningsPerShareBasic", "2021-12-31")[4] is True


def test_leaves_out_segments_quarters_and_empty_values():
    con = build()
    keys = set(con.execute("SELECT tag, period_end, qtrs FROM annual_values").fetchall())
    assert keys == {
        ("NetIncomeLoss", datetime.date(2022, 12, 31), 4),
        ("NetIncomeLoss", datetime.date(2021, 12, 31), 4),
        ("EarningsPerShareBasic", datetime.date(2022, 12, 31), 4),
        ("EarningsPerShareBasic", datetime.date(2021, 12, 31), 4),
        ("Assets", datetime.date(2025, 1, 31), 0),
    }


def test_fiscal_year_is_the_year_the_period_ends():
    con = build()
    result = con.execute(
        "SELECT fiscal_year, year_end_month, copies, restated FROM annual_values "
        "WHERE tag = 'Assets'"
    ).fetchone()
    assert result == (2025, 1, 1, False)
