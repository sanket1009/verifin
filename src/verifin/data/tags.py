"""Build the tags table from the SEC tag.txt files."""

import duckdb


def load_tags(con: duckdb.DuckDBPyConnection, quarter_dirs: list[str]) -> None:
    """Create the tags table: what each XBRL tag means.

    Reads tag.txt from every quarter folder given. Keeps every standard tag
    (us-gaap, ifrs, dei, srt) and only the custom tags that belong to a
    filing in the filings table, so the filings table must already exist.
    Joins to facts on (tag, version).
    The same standard tag appears in every quarter's file;
    only one copy per (tag, version) is kept, preferring a copy that has a definition.
    """

    tag_paths = [f"{quarter_dir}/tag.txt" for quarter_dir in quarter_dirs]

    con.execute("""
        CREATE OR REPLACE TABLE tags (
            tag VARCHAR NOT NULL,
            version VARCHAR NOT NULL,
            custom BOOLEAN NOT NULL,
            datatype VARCHAR NOT NULL,
            iord VARCHAR NOT NULL,
            crdr VARCHAR,
            tlabel VARCHAR NOT NULL,
            doc VARCHAR,
            PRIMARY KEY (tag, version)
        )
    """)

    con.execute(
        """
        INSERT INTO tags
        SELECT
            t.tag,
            t.version,
            CAST(t.custom AS BOOLEAN),
            t.datatype,
            t.iord,
            t.crdr,
            t.tlabel,
            t.doc
        FROM read_csv(
            ?, delim = '\t', header = true, quote = '"', escape = '"', all_varchar = true
        ) AS t
        WHERE t.custom = '0'
            OR t.version IN (SELECT adsh FROM filings)
        QUALIFY row_number() OVER (PARTITION BY t.tag, t.version ORDER BY t.doc IS NULL) = 1
        """,
        [tag_paths],
    )
