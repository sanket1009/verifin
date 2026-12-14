"""Build the line_items table from the SEC pre.txt files."""

import duckdb


def load_line_items(con: duckdb.DuckDBPyConnection, quarter_dirs: list[str]) -> None:
    """Create the line_items table: where each tag appears in a filing's statements.

    Reads pre.txt from every quarter folder given. Each row is one line of one
    statement (for example, Alphabet's income statement, line 12, "Net income").
    The filings table must already exist, because only lines from filings in it
    are kept. Joins to facts on (adsh, tag, version).
    """

    pre_paths = [f"{quarter_dir}/pre.txt" for quarter_dir in quarter_dirs]

    con.execute("""
        CREATE OR REPLACE TABLE line_items (
            adsh VARCHAR NOT NULL,
            report INTEGER NOT NULL,
            line INTEGER NOT NULL,
            stmt VARCHAR,
            inpth BOOLEAN NOT NULL,
            tag VARCHAR NOT NULL,
            version VARCHAR NOT NULL,
            plabel VARCHAR NOT NULL,
            negating BOOLEAN NOT NULL,
            PRIMARY KEY (adsh, report, line)
        )
    """)

    con.execute(
        """
        INSERT INTO line_items
        SELECT
            p.adsh,
            CAST(p.report AS INTEGER),
            CAST(p.line AS INTEGER),
            p.stmt,
            CAST(p.inpth AS BOOLEAN),
            p.tag,
            p.version,
            p.plabel,
            CAST(p.negating AS BOOLEAN)
        FROM read_csv(
            ?, delim = '\t', header = true, quote = '"', escape = '"', all_varchar = true
        ) AS p
        WHERE p.adsh IN (SELECT adsh FROM filings)
        """,
        [pre_paths],
    )
