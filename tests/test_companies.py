import duckdb

from verifin.data.companies import load_companies

# A tiny S&P 500 list: one company with one ticker, one with two share classes.
SAMPLE_CSV = """\
Symbol,Security,GICS Sector,GICS Sub-Industry,CIK
MMM,3M,Industrials,Industrial Conglomerates,66740
GOOGL,Alphabet Inc. (Class A),Communication Services,Interactive Media & Services,1652044
GOOG,Alphabet Inc. (Class C),Communication Services,Interactive Media & Services,1652044
"""


def build(tmp_path):
    csv_path = tmp_path / "sp500.csv"
    csv_path.write_text(SAMPLE_CSV)
    con = duckdb.connect()
    load_companies(con, str(csv_path))
    return con


def test_one_row_per_company(tmp_path):
    con = build(tmp_path)
    assert con.execute("SELECT COUNT(*) FROM companies").fetchone() == (2,)


def test_share_classes_merged(tmp_path):
    con = build(tmp_path)
    row = con.execute("SELECT name, tickers FROM companies WHERE cik = 1652044").fetchone()
    assert row == ("Alphabet Inc.", ["GOOG", "GOOGL"])


def test_single_class_company_unchanged(tmp_path):
    con = build(tmp_path)
    row = con.execute("SELECT name, tickers FROM companies WHERE cik = 66740").fetchone()
    assert row == ("3M", ["MMM"])
