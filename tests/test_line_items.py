import duckdb

from verifin.data.line_items import load_line_items

PRE_COLUMNS = [
    "adsh",
    "report",
    "line",
    "stmt",
    "inpth",
    "rfile",
    "tag",
    "version",
    "plabel",
    "negating",
]

ALPHABET_10K = "0001652044-25-000014"
SMALL_10K = "0009999999-25-000001"

# The annual reports of S&P 500 companies (what the filings table holds).
FILINGS_ADSH = [ALPHABET_10K]


def pre_row(adsh, report, line, stmt, inpth, tag, plabel, negating):
    """One pre.txt row: a us-gaap/2024 tag shown in an HTML statement."""
    return [adsh, report, line, stmt, inpth, "H", tag, "us-gaap/2024", plabel, negating]


PRE_ROWS = [
    # 1. Alphabet income statement, net income: keep
    pre_row(ALPHABET_10K, "5", "12", "IS", "0", "NetIncomeLoss", "Net income", "0"),
    # 2. Alphabet income statement, an earlier line: keep (sorts before line 12)
    pre_row(ALPHABET_10K, "5", "3", "IS", "0", "CostOfRevenue", "Cost of revenues", "0"),
    # 3. Alphabet balance sheet, small print under the statement: keep, inpth True
    pre_row(
        ALPHABET_10K,
        "4",
        "9",
        "BS",
        "1",
        "PreferredStockParOrStatedValuePerShare",
        "Preferred stock, par value per share",
        "0",
    ),
    # 4. Alphabet income statement, shown with the sign flipped: keep, negating True
    pre_row(ALPHABET_10K, "5", "9", "IS", "0", "InterestExpense", "Interest expense", "1"),
    # 5. Small company, not in filings: drop
    pre_row(SMALL_10K, "2", "1", "BS", "0", "Assets", "Total assets", "0"),
]


def write_pre(quarter_dir, rows):
    quarter_dir.mkdir()
    lines = ["\t".join(PRE_COLUMNS)] + ["\t".join(row) for row in rows]
    (quarter_dir / "pre.txt").write_text("\n".join(lines) + "\n")


def build(tmp_path):
    con = duckdb.connect()
    con.execute("CREATE TABLE filings (adsh VARCHAR PRIMARY KEY)")
    con.executemany("INSERT INTO filings VALUES (?)", [[adsh] for adsh in FILINGS_ADSH])
    write_pre(tmp_path / "2025q1", PRE_ROWS)
    load_line_items(con, [str(tmp_path / "2025q1")])
    return con


def test_keeps_only_lines_from_filings(tmp_path):
    con = build(tmp_path)
    kept = set(con.execute("SELECT adsh, report, line FROM line_items").fetchall())
    assert kept == {
        (ALPHABET_10K, 5, 12),
        (ALPHABET_10K, 5, 3),
        (ALPHABET_10K, 4, 9),
        (ALPHABET_10K, 5, 9),
    }


def test_lines_sort_as_numbers(tmp_path):
    con = build(tmp_path)
    lines = con.execute("SELECT line FROM line_items WHERE report = 5 ORDER BY line").fetchall()
    assert lines == [(3,), (9,), (12,)]


def test_inpth_and_negating_are_booleans(tmp_path):
    con = build(tmp_path)
    rows = set(con.execute("SELECT tag, inpth, negating FROM line_items").fetchall())
    assert rows == {
        ("NetIncomeLoss", False, False),
        ("CostOfRevenue", False, False),
        ("PreferredStockParOrStatedValuePerShare", True, False),
        ("InterestExpense", False, True),
    }
