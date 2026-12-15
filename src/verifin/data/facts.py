"""Build the facts table from the SEC num.txt files."""

import duckdb


def load_facts(con: duckdb.DuckDBPyConnection, quarter_dirs: list[str]) -> None:
    """Create the facts table: annual financial data from SEC filings.

    Reads num.txt from every quarter folder given. The filings table must
    already exist, because only facts from filings in it are kept.
    """

    num_paths = [f"{quarter_dir}/num.txt" for quarter_dir in quarter_dirs]

    con.execute("""
        CREATE OR REPLACE TABLE facts (
            adsh VARCHAR NOT NULL,
            tag VARCHAR NOT NULL,
            version VARCHAR NOT NULL,
            ddate DATE NOT NULL,
            qtrs INTEGER NOT NULL,
            segments VARCHAR,
            coreg VARCHAR,
            value DECIMAL(28, 4),
            uom VARCHAR NOT NULL
        )
    """)

    con.execute(
        """
        INSERT INTO facts
        SELECT
            n.adsh,
            n.tag,
            n.version,
            CAST(strptime(n.ddate, '%Y%m%d') AS DATE),
            CAST(n.qtrs AS INTEGER),
            n.segments,
            n.coreg,
            TRY_CAST(n.value AS DECIMAL(28, 4)),
            n.uom
        FROM read_csv(
            ?, delim = '\t', header = true, quote = '"', escape = '"', all_varchar = true
        ) AS n
        WHERE n.adsh IN (SELECT adsh FROM filings)
            AND n.uom = 'USD'
        """,
        [num_paths],
    )
