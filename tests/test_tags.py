import duckdb

from verifin.data.tags import load_tags

TAG_COLUMNS = [
    "tag",
    "version",
    "custom",
    "abstract",
    "datatype",
    "iord",
    "crdr",
    "tlabel",
    "doc",
]

ALPHABET_10K = "0001652044-25-000014"
SMALL_10K = "0009999999-25-000001"

# The annual reports of S&P 500 companies (what the filings table holds).
FILINGS_ADSH = [ALPHABET_10K]

TAG_ROWS = [
    # 1. Standard tag, version is not an adsh: keep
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
    # 2. Alphabet's own custom tag, from a filing we loaded: keep
    [
        "AccruedRevenueShare",
        ALPHABET_10K,
        "1",
        "0",
        "monetary",
        "I",
        "C",
        "Accrued Revenue Share",
        "",
    ],
    # 3. Small company's custom tag, from a filing we did not load: drop
    [
        "SomeSmallCoTag",
        SMALL_10K,
        "1",
        "0",
        "monetary",
        "D",
        "D",
        "Some Small Co Tag",
        "",
    ],
    # 4. Share count: standard, no debit or credit side: keep, crdr NULL
    [
        "WeightedAverageNumberOfSharesOutstandingBasic",
        "us-gaap/2024",
        "0",
        "0",
        "shares",
        "D",
        "",
        "Weighted Average Number of Shares Outstanding, Basic",
        "Number of [basic] shares or units outstanding over the period.",
    ],
]


def write_tag(quarter_dir, rows):
    quarter_dir.mkdir()
    lines = ["\t".join(TAG_COLUMNS)] + ["\t".join(row) for row in rows]
    (quarter_dir / "tag.txt").write_text("\n".join(lines) + "\n")


def build(tmp_path):
    con = duckdb.connect()
    con.execute("CREATE TABLE filings (adsh VARCHAR PRIMARY KEY)")
    con.executemany("INSERT INTO filings VALUES (?)", [[adsh] for adsh in FILINGS_ADSH])
    write_tag(tmp_path / "2025q1", TAG_ROWS)
    load_tags(con, [str(tmp_path / "2025q1")])
    return con


def test_keeps_standard_tags_and_custom_tags_from_filings(tmp_path):
    con = build(tmp_path)
    kept = set(con.execute("SELECT tag, version FROM tags").fetchall())
    assert kept == {
        ("NetIncomeLoss", "us-gaap/2024"),
        ("AccruedRevenueShare", ALPHABET_10K),
        ("WeightedAverageNumberOfSharesOutstandingBasic", "us-gaap/2024"),
    }


def test_custom_is_a_boolean(tmp_path):
    con = build(tmp_path)
    rows = set(con.execute("SELECT tag, custom FROM tags").fetchall())
    assert rows == {
        ("NetIncomeLoss", False),
        ("AccruedRevenueShare", True),
        ("WeightedAverageNumberOfSharesOutstandingBasic", False),
    }


def test_empty_crdr_and_doc_are_null(tmp_path):
    con = build(tmp_path)
    crdr = con.execute(
        "SELECT crdr FROM tags WHERE tag = 'WeightedAverageNumberOfSharesOutstandingBasic'"
    ).fetchone()
    doc = con.execute("SELECT doc FROM tags WHERE tag = 'AccruedRevenueShare'").fetchone()
    assert crdr == (None,)
    assert doc == (None,)


def test_keeps_one_copy_per_tag_across_quarters_preferring_a_definition(tmp_path):
    # The same standard tag in two quarter files. The first copy has no
    # definition, so keeping whichever copy comes first would lose it.
    without_doc = [*TAG_ROWS[0][:8], ""]
    with_doc = TAG_ROWS[0]
    write_tag(tmp_path / "2025q1", [without_doc])
    write_tag(tmp_path / "2025q2", [with_doc])
    con = duckdb.connect()
    con.execute("CREATE TABLE filings (adsh VARCHAR PRIMARY KEY)")
    load_tags(con, [str(tmp_path / "2025q1"), str(tmp_path / "2025q2")])
    rows = con.execute("SELECT tag, version, doc FROM tags").fetchall()
    assert rows == [("NetIncomeLoss", "us-gaap/2024", with_doc[8])]
