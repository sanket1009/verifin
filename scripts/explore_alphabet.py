"""Check Alphabet's fiscal 2024 balance sheet: assets = liabilities + equity.

Joins the SEC sub, num and tag tables from one quarterly zip with DuckDB.

Run from the project root:
    uv run python scripts/explore_alphabet.py
"""

import duckdb

QUARTER_DIR = "data/raw/2025q1"

NUM_COLUMNS = {
    "adsh": "VARCHAR",
    "tag": "VARCHAR",
    "version": "VARCHAR",
    "ddate": "INTEGER",
    "qtrs": "INTEGER",
    "uom": "VARCHAR",
    "segments": "VARCHAR",
    "coreg": "VARCHAR",
    "value": "DECIMAL(28, 4)",
    "footnote": "VARCHAR",
}

con = duckdb.connect()

con.read_csv(
    f"{QUARTER_DIR}/sub.txt", delimiter="\t", header=True, quotechar="", all_varchar=True
).create_view("sub")
con.read_csv(
    f"{QUARTER_DIR}/num.txt", delimiter="\t", header=True, quotechar="", dtype=NUM_COLUMNS
).create_view("num")
con.read_csv(
    f"{QUARTER_DIR}/tag.txt", delimiter="\t", header=True, quotechar="", all_varchar=True
).create_view("tag")

query = """
SELECT s.name, n.tag, n.ddate, n.qtrs, n.value, t.tlabel
FROM num n
JOIN sub s ON n.adsh = s.adsh
JOIN tag t ON n.tag = t.tag AND n.version = t.version
WHERE s.name = 'ALPHABET INC.'
  AND s.form = '10-K'
  AND n.tag IN ('Assets', 'LiabilitiesAndStockholdersEquity')
  AND n.ddate = 20241231
  AND n.qtrs = 0
  AND n.segments IS NULL
"""

con.sql(query).show()
