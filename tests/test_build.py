import duckdb

from verifin.data.build import build_database, find_problems

ALPHABET_10K = "0001652044-25-000014"

# One S&P 500 company (Alphabet) and one annual report: the smallest data that
# fills all five tables and passes every check in find_problems.
SP500_CSV = """\
Symbol,Security,GICS Sector,GICS Sub-Industry,CIK
GOOGL,Alphabet Inc. (Class A),Communication Services,Interactive Media & Services,1652044
"""

SUB = [
    ["adsh", "cik", "fye", "form", "period", "fy", "fp", "filed", "prevrpt"],
    [ALPHABET_10K, "1652044", "1231", "10-K", "20241231", "2024", "FY", "20250205", "0"],
]


def num_row(tag, ddate, qtrs, value):
    """One num.txt row: a company-total US dollar value from Alphabet's 10-K."""
    return [ALPHABET_10K, tag, "us-gaap/2024", ddate, qtrs, "USD", "", "", value, ""]


NUM = [
    ["adsh", "tag", "version", "ddate", "qtrs", "uom", "segments", "coreg", "value", "footnote"],
    # Net income for three years: the known answer find_problems checks
    num_row("NetIncomeLoss", "20221231", "4", "59972000000.0000"),
    num_row("NetIncomeLoss", "20231231", "4", "73795000000.0000"),
    num_row("NetIncomeLoss", "20241231", "4", "100118000000.0000"),
    # A balance sheet total, used to make a duplicate in one test
    num_row("Assets", "20241231", "0", "450256000000.0000"),
]

TAG = [
    ["tag", "version", "custom", "abstract", "datatype", "iord", "crdr", "tlabel", "doc"],
    [
        "NetIncomeLoss",
        "us-gaap/2024",
        "0",
        "0",
        "monetary",
        "D",
        "C",
        "Net Income (Loss) Attributable to Parent",
        "The portion of profit or loss for the period attributable to the parent.",
    ],
]

# No predecessors in this fake data: just the header row.
PREDECESSORS_CSV = "old_cik,cik,first_fy,last_fy,note\n"

PRE = [
    ["adsh", "report", "line", "stmt", "inpth", "rfile", "tag", "version", "plabel", "negating"],
    [ALPHABET_10K, "5", "12", "IS", "0", "H", "NetIncomeLoss", "us-gaap/2024", "Net income", "0"],
]


def write_tsv(path, rows):
    path.write_text("\n".join("\t".join(row) for row in rows) + "\n")


def build(tmp_path):
    """Write the fake input files, build the database, return its path."""
    csv_path = tmp_path / "sp500.csv"
    csv_path.write_text(SP500_CSV)
    predecessors_path = tmp_path / "predecessors.csv"
    predecessors_path.write_text(PREDECESSORS_CSV)
    quarter_dir = tmp_path / "2025q1"
    quarter_dir.mkdir()
    write_tsv(quarter_dir / "sub.txt", SUB)
    write_tsv(quarter_dir / "num.txt", NUM)
    write_tsv(quarter_dir / "tag.txt", TAG)
    write_tsv(quarter_dir / "pre.txt", PRE)
    db_path = str(tmp_path / "verifin.duckdb")
    build_database(db_path, str(csv_path), str(predecessors_path), [str(quarter_dir)])
    return db_path


def test_builds_all_five_tables(tmp_path):
    db_path = build(tmp_path)
    with duckdb.connect(db_path) as con:
        counts = {
            table: con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            for table in ["companies", "filings", "facts", "tags", "line_items"]
        }
    assert counts == {"companies": 1, "filings": 1, "facts": 4, "tags": 1, "line_items": 1}


def test_good_build_has_no_problems(tmp_path):
    db_path = build(tmp_path)
    with duckdb.connect(db_path) as con:
        assert find_problems(con) == []


def test_starts_fresh(tmp_path):
    db_path = str(tmp_path / "verifin.duckdb")
    with duckdb.connect(db_path) as con:
        con.execute("CREATE TABLE old_table (x INTEGER)")
    build(tmp_path)
    with duckdb.connect(db_path) as con:
        tables = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
    assert "old_table" not in tables


def test_finds_empty_table(tmp_path):
    db_path = build(tmp_path)
    with duckdb.connect(db_path) as con:
        con.execute("DELETE FROM line_items")
        assert find_problems(con) == ["line_items is empty"]


def test_finds_duplicate_facts(tmp_path):
    db_path = build(tmp_path)
    with duckdb.connect(db_path) as con:
        con.execute("INSERT INTO facts SELECT * FROM facts WHERE tag = 'Assets'")
        assert find_problems(con) == ["facts has 1 duplicate rows"]


def test_finds_wrong_net_income(tmp_path):
    db_path = build(tmp_path)
    with duckdb.connect(db_path) as con:
        con.execute(
            "UPDATE facts SET value = 1 WHERE ddate = DATE '2024-12-31' AND tag = 'NetIncomeLoss'"
        )
        problems = find_problems(con)
    assert len(problems) == 1
    assert problems[0].startswith("Alphabet net income: expected")


def add_company(con, cik, name):
    con.execute("INSERT INTO companies VALUES (?, ?, ['X'], 'Energy', 'Oil')", [cik, name])


def test_finds_company_without_filings(tmp_path):
    db_path = build(tmp_path)
    with duckdb.connect(db_path) as con:
        add_company(con, 34088, "Old Oil Co")
        assert find_problems(con) == [
            "Old Oil Co (CIK 34088) has no annual report in the last 15 months"
        ]


def test_finds_company_whose_last_filing_is_old(tmp_path):
    db_path = build(tmp_path)
    with duckdb.connect(db_path) as con:
        add_company(con, 34088, "Old Oil Co")
        # Last annual report filed two years before the newest filing (2025-02-05).
        con.execute("""
            INSERT INTO filings VALUES ('0000034088-23-000001', 34088, 34088, '10-K',
                2022, 'FY', '1231', DATE '2022-12-31', DATE '2023-02-01', false)
        """)
        assert find_problems(con) == [
            "Old Oil Co (CIK 34088) has no annual report in the last 15 months"
        ]


def test_known_new_company_is_not_a_problem(tmp_path):
    db_path = build(tmp_path)
    with duckdb.connect(db_path) as con:
        add_company(con, 2089271, "Honeywell Aerospace")
        assert find_problems(con) == []
