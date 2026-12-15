"""Look at the S&P 500 list and match it to the SEC filings in one quarter.

Run from the project root:
    uv run python scripts/explore_sp500.py
"""

import duckdb

SP500_CSV = "reference/sp500_constituents_2026-12-08.csv"
QUARTER_DIR = "data/raw/2025q1"

con = duckdb.connect()

con.read_csv(SP500_CSV, header=True).create_view("sp500")
con.read_csv(
    f"{QUARTER_DIR}/sub.txt", delimiter="\t", header=True, quotechar="", all_varchar=True
).create_view("sub")

print("1. Rows in the list vs distinct companies (CIKs)")
con.sql("""
SELECT COUNT(*) AS rows, COUNT(DISTINCT CIK) AS companies
FROM sp500
""").show()

print("2. Companies that appear more than once")
con.sql("""
SELECT CIK, list(Symbol) AS symbols, any_value(Security) AS security
FROM sp500
GROUP BY CIK
HAVING COUNT(*) > 1
ORDER BY CIK
""").show()

print("3. Reports filed by S&P 500 companies in 2025 Q1, by form type")
con.sql("""
SELECT sub.form, COUNT(*) AS reports
FROM sp500
JOIN sub ON sp500.CIK = CAST(sub.cik AS BIGINT)
GROUP BY sub.form
ORDER BY reports DESC
""").show()
