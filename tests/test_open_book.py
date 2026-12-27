"""Tests for the open book message, with a tiny database made for the tests."""

from decimal import Decimal

import duckdb
import pytest

from verifin.evals.open_book import (
    build_prompt,
    company_text,
    find_companies,
    format_number,
    format_row,
)

PFIZER_TEXT = """Pfizer
EarningsPerShareDiluted | 2023-12-31 | 0.37
Revenues | 2021-12-31 | 81288000000
Revenues | 2022-12-31 | 101175000000 | first reported 100330000000"""


@pytest.fixture
def data():
    """A database with two companies, one filing each, and a few yearly numbers."""
    con = duckdb.connect()
    con.execute("CREATE TABLE companies (cik BIGINT, name VARCHAR)")
    con.execute("INSERT INTO companies VALUES (78003, 'Pfizer'), (12927, 'Boeing')")
    con.execute("CREATE TABLE filings (adsh VARCHAR, company_cik BIGINT)")
    con.execute("INSERT INTO filings VALUES ('pfizer-10k', 78003), ('boeing-10k', 12927)")
    con.execute("""
        CREATE TABLE annual_values (
            company_cik BIGINT, tag VARCHAR, period_end DATE,
            value DECIMAL(28, 4), first_value DECIMAL(28, 4)
        )
    """)
    con.execute("""
        INSERT INTO annual_values VALUES
            (78003, 'Revenues', '2022-12-31', 101175000000, 100330000000),
            (78003, 'Revenues', '2021-12-31', 81288000000, 81288000000),
            (78003, 'EarningsPerShareDiluted', '2023-12-31', 0.37, 0.37),
            (12927, 'Revenues', '2024-12-31', 66517000000, 66517000000)
    """)
    return con


@pytest.mark.parametrize(
    ("number", "expected"),
    [
        ("3887000000.0000", "3887000000"),
        ("1.4100", "1.41"),
        ("0.3700", "0.37"),
        ("0.0000", "0"),
        ("-11817000000.0000", "-11817000000"),
    ],
)
def test_numbers_lose_only_the_extra_zeros(number, expected):
    assert format_number(Decimal(number)) == expected


def test_first_reported_is_left_out_when_the_number_never_changed():
    row = ("Revenues", "2024-12-31", Decimal("63627000000.0000"), Decimal("63627000000.0000"))
    assert format_row(row) == "Revenues | 2024-12-31 | 63627000000"


def test_company_text_has_the_name_then_only_its_own_numbers_in_order(data):
    assert company_text(data, 78003) == PFIZER_TEXT


def test_companies_are_found_from_filing_ids(data):
    assert find_companies(data, "pfizer-10k") == [78003]
    assert find_companies(data, "boeing-10k;pfizer-10k") == [12927, 78003]
    assert find_companies(data, "") == []


def test_prompt_has_every_company_and_ends_with_the_question(data):
    row = {"source": "pfizer-10k;boeing-10k", "question": "Which had more?", "answer": "Pfizer!"}
    boeing_text = "Boeing\nRevenues | 2024-12-31 | 66517000000"
    expected = f"{PFIZER_TEXT}\n\n{boeing_text}\n\nQuestion: Which had more?"
    assert build_prompt(data, row) == expected


def test_prompt_without_a_filing_is_only_the_question(data):
    row = {"source": "", "question": "What was Toyota's revenue?"}
    assert build_prompt(data, row) == "Question: What was Toyota's revenue?"
