"""Build the open book prompt: one company's yearly numbers as text, above the question."""

from decimal import Decimal

import duckdb


def read_company_rows(data: duckdb.DuckDBPyConnection, cik: int) -> list[tuple]:
    """Return every yearly number for one company, sorted by item and date."""
    return data.execute(
        """
        Select tag, period_end, value, first_value
        FROM annual_values
        WHERE company_cik = ?
        ORDER BY tag, period_end
        """,
        [cik],
    ).fetchall()


def format_number(number: Decimal) -> str:
    """Return the number as a plain text, without the extra zeros after the decimal points."""
    return str(number).rstrip("0").rstrip(".")


def format_row(row: tuple) -> str:
    """Return one row as a line of text, with the first reported number if it changed later"""
    tag, period_end, value, first_value = row
    line = f"{tag} | {period_end} | {format_number(value)}"
    if value != first_value:
        line = line + f" | first reported {format_number(first_value)}"
    return line


def company_text(data: duckdb.DuckDBPyConnection, cik: int) -> str:
    """Return a company's name and all its yearly numbers as text, one line per number."""
    name = data.execute("SELECT name FROM companies WHERE cik = ?", [cik]).fetchone()[0]
    lines = [name]
    for row in read_company_rows(data, cik):
        lines.append(format_row(row))
    return "\n".join(lines)
