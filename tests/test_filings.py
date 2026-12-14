import datetime

import duckdb

from verifin.data.filings import load_filings

SUB_COLUMNS = ["adsh", "cik", "fye", "form", "period", "fy", "fp", "filed", "prevrpt"]


def sub_row(adsh, cik, form, period, filed, fp="FY"):
    """One sub.txt row. Fiscal year ends Dec 31; fy is the year of the period end."""
    return [adsh, cik, "1231", form, period, period[:4], fp, filed, "0"]


SUB_ROWS = [
    # 1. Alphabet annual report: keep
    sub_row("0001652044-25-000014", "1652044", "10-K", "20241231", "20250205"),
    # 2. Alphabet quarterly report: drop
    sub_row("0001652044-25-000043", "1652044", "10-Q", "20250331", "20250425", fp="Q1"),
    # 3. Trimble amended annual report: keep
    sub_row("0000864749-25-000011", "864749", "10-K/A", "20231231", "20250116"),
    # 4. SharkNinja foreign annual report: drop
    sub_row("0001957132-25-000006", "1957132", "20-F", "20241231", "20250331"),
    # 5. Small company, not in the S&P 500: drop
    sub_row("0009999999-25-000001", "9999999", "10-K", "20241231", "20250301"),
]

# The S&P 500 companies among them (the small company is not in the index),
# plus today's ExxonMobil and APA for the predecessor tests.
SP500_CIKS = [1652044, 864749, 1957132, 2115436, 1841666]

# Old CIKs whose filings belong to a company today: (old_cik, cik, first_fy, last_fy)
PREDECESSORS = [
    (34088, 2115436, None, None),  # ExxonMobil before its 2026 move to Texas
    (6769, 1841666, 2019, 2020),  # Apache before APA became its parent
]

PREDECESSOR_ROWS = [
    # 1. ExxonMobil 10-K under its old CIK: keep, belongs to today's ExxonMobil
    sub_row("0000034088-25-000010", "34088", "10-K", "20241231", "20250219"),
    # 2. Apache FY2020 10-K, inside the mapped years: keep, belongs to APA
    sub_row("0000006769-21-000007", "6769", "10-K", "20201231", "20210226"),
    # 3. Apache FY2021 10-K, after APA became its parent: drop
    sub_row("0000006769-22-000010", "6769", "10-K", "20211231", "20220222"),
    # 4. APA's own FY2021 10-K: keep, belongs to APA
    sub_row("0001841666-22-000010", "1841666", "10-K", "20211231", "20220222"),
]


def write_sub(quarter_dir, rows):
    quarter_dir.mkdir()
    lines = ["\t".join(SUB_COLUMNS)] + ["\t".join(row) for row in rows]
    (quarter_dir / "sub.txt").write_text("\n".join(lines) + "\n")


def build(tmp_path, quarters):
    con = duckdb.connect()
    con.execute("CREATE TABLE companies (cik BIGINT PRIMARY KEY)")
    con.executemany("INSERT INTO companies VALUES (?)", [[cik] for cik in SP500_CIKS])
    con.execute(
        "CREATE TABLE cik_predecessors "
        "(old_cik BIGINT, cik BIGINT, first_fy INTEGER, last_fy INTEGER, note VARCHAR)"
    )
    con.executemany(
        "INSERT INTO cik_predecessors VALUES (?, ?, ?, ?, 'test')", [list(p) for p in PREDECESSORS]
    )
    quarter_dirs = []
    for name, rows in quarters.items():
        write_sub(tmp_path / name, rows)
        quarter_dirs.append(str(tmp_path / name))
    load_filings(con, quarter_dirs)
    return con


def test_keeps_only_sp500_annual_reports(tmp_path):
    con = build(tmp_path, {"2025q1": SUB_ROWS})
    kept = {row[0] for row in con.execute("SELECT adsh FROM filings").fetchall()}
    assert kept == {"0001652044-25-000014", "0000864749-25-000011"}


def test_converts_types(tmp_path):
    con = build(tmp_path, {"2025q1": SUB_ROWS})
    row = con.execute(
        "SELECT fy, period, filed, prevrpt FROM filings WHERE adsh = '0001652044-25-000014'"
    ).fetchone()
    assert row == (2024, datetime.date(2024, 12, 31), datetime.date(2025, 2, 5), False)


def test_reads_several_quarters(tmp_path):
    con = build(tmp_path, {"2025q1": SUB_ROWS[:1], "2025q2": SUB_ROWS[2:3]})
    assert con.execute("SELECT COUNT(*) FROM filings").fetchone() == (2,)


def test_predecessor_filings_belong_to_todays_company(tmp_path):
    con = build(tmp_path, {"2025q1": PREDECESSOR_ROWS})
    rows = set(con.execute("SELECT adsh, cik, company_cik FROM filings").fetchall())
    assert rows == {
        ("0000034088-25-000010", 34088, 2115436),
        ("0000006769-21-000007", 6769, 1841666),
        ("0001841666-22-000010", 1841666, 1841666),
    }


def test_company_cik_equals_cik_for_current_filers(tmp_path):
    con = build(tmp_path, {"2025q1": SUB_ROWS})
    rows = con.execute("SELECT cik, company_cik FROM filings").fetchall()
    assert all(cik == company_cik for cik, company_cik in rows)
