import datetime
from decimal import Decimal

import duckdb

from verifin.data.facts import load_facts

NUM_COLUMNS = [
    "adsh",
    "tag",
    "version",
    "ddate",
    "qtrs",
    "uom",
    "segments",
    "coreg",
    "value",
    "footnote",
]

ALPHABET_10K = "0001652044-25-000014"
TRIMBLE_10KA = "0000864749-25-000011"
ALPHABET_10Q = "0001652044-25-000043"
SMALL_10K = "0009999999-25-000001"

# The annual reports of S&P 500 companies (what the filings table holds).
FILINGS_ADSH = [ALPHABET_10K, TRIMBLE_10KA]


def num_row(adsh, tag, segments, uom, value):
    """One num.txt row: a full-year value for fiscal 2024, parent company."""
    return [adsh, tag, "us-gaap/2024", "20241231", "4", uom, segments, "", value, ""]


NUM_ROWS = [
    # 1. Alphabet net income, company total: keep
    num_row(ALPHABET_10K, "NetIncomeLoss", "", "USD", "100118000000.0000"),
    # 2. The same number in the equity statement, as a segment: keep
    num_row(
        ALPHABET_10K,
        "NetIncomeLoss",
        "EquityComponents=RetainedEarnings;",
        "USD",
        "100118000000.0000",
    ),
    # 3. Shares outstanding, counted in shares not dollars: drop
    num_row(
        ALPHABET_10K, "WeightedAverageNumberOfSharesOutstandingBasic", "", "shares", "12447000000"
    ),
    # 4. Trimble assets with no value reported: keep, value NULL
    num_row(TRIMBLE_10KA, "Assets", "", "USD", ""),
    # 5. Alphabet quarterly report, not in filings: drop
    num_row(ALPHABET_10Q, "NetIncomeLoss", "", "USD", "34540000000.0000"),
    # 6. Small company, not in filings: drop
    num_row(SMALL_10K, "Assets", "", "USD", "5000000.0000"),
]


def write_num(quarter_dir, rows):
    quarter_dir.mkdir()
    lines = ["\t".join(NUM_COLUMNS)] + ["\t".join(row) for row in rows]
    (quarter_dir / "num.txt").write_text("\n".join(lines) + "\n")


def build(tmp_path):
    con = duckdb.connect()
    con.execute("CREATE TABLE filings (adsh VARCHAR PRIMARY KEY)")
    con.executemany("INSERT INTO filings VALUES (?)", [[adsh] for adsh in FILINGS_ADSH])
    write_num(tmp_path / "2025q1", NUM_ROWS)
    load_facts(con, [str(tmp_path / "2025q1")])
    return con


def test_keeps_only_usd_facts_from_filings(tmp_path):
    con = build(tmp_path)
    kept = set(con.execute("SELECT adsh, tag, segments FROM facts").fetchall())
    assert kept == {
        (ALPHABET_10K, "NetIncomeLoss", None),
        (ALPHABET_10K, "NetIncomeLoss", "EquityComponents=RetainedEarnings;"),
        (TRIMBLE_10KA, "Assets", None),
    }


def test_converts_types(tmp_path):
    con = build(tmp_path)
    row = con.execute(
        "SELECT ddate, qtrs, value FROM facts WHERE tag = 'NetIncomeLoss' AND segments IS NULL"
    ).fetchone()
    assert row == (datetime.date(2024, 12, 31), 4, Decimal("100118000000.0000"))


def test_empty_value_is_null_not_zero(tmp_path):
    con = build(tmp_path)
    row = con.execute("SELECT value FROM facts WHERE adsh = ?", [TRIMBLE_10KA]).fetchone()
    assert row == (None,)


def test_company_total_has_empty_segments_and_coreg(tmp_path):
    con = build(tmp_path)
    totals = con.execute(
        """
        SELECT value FROM facts
        WHERE tag = 'NetIncomeLoss' AND segments IS NULL AND coreg IS NULL
        """
    ).fetchall()
    assert totals == [(Decimal("100118000000.0000"),)]


def test_quoted_value_with_tabs_stays_one_column(tmp_path):
    # The SEC wraps a value that contains tabs in double quotes, so the tabs
    # do not start new columns (seen in 2022 Q4 and later).
    segments = "InvestmentIdentifier=Loan A\tFirst Lien\tL + 6.25%;"
    row = num_row(ALPHABET_10K, "InvestmentOwnedAtCost", f'"{segments}"', "USD", "100.0000")
    con = duckdb.connect()
    con.execute("CREATE TABLE filings (adsh VARCHAR PRIMARY KEY)")
    con.executemany("INSERT INTO filings VALUES (?)", [[adsh] for adsh in FILINGS_ADSH])
    write_num(tmp_path / "2025q1", [row])
    load_facts(con, [str(tmp_path / "2025q1")])
    loaded = con.execute("SELECT segments, value FROM facts").fetchall()
    assert loaded == [(segments, Decimal("100.0000"))]
