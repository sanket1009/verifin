"""Tests for the scoring code: reading the model's answer and comparing it with the gold set."""

import csv
from pathlib import Path

import pytest

from verifin.evals.scoring import (
    COMPANY_NAMES,
    EXPECTED_PHRASES,
    company_match,
    dollars_match,
    is_correct,
    percent_match,
    phrase_match,
    read_answer_line,
    read_dollars,
    read_percent,
)

GOLD_SET = Path(__file__).parent.parent / "reference" / "gold_set.csv"

UPS_NET_INCOME = {"type": "lookup", "unit": "USD", "answer": "5782000000"}
JPMORGAN_MARGIN = {"type": "calculated", "unit": "percent", "answer": "31.34"}
FASTER_GROWTH = {"type": "comparison", "unit": "company", "answer": "Goldman Sachs"}
UNANSWERABLE = {"type": "unanswerable", "unit": "", "answer": ""}
AMBIGUOUS = {"type": "ambiguous", "unit": "", "answer": ""}


def read_gold_set() -> list[dict]:
    """Return the gold set rows as dictionaries."""
    with GOLD_SET.open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


# Reading the answer line


def test_answer_line_is_the_text_after_answer():
    assert read_answer_line("It fell in 2024.\nAnswer: $5.782 billion") == "$5.782 billion"


def test_last_answer_line_wins():
    assert read_answer_line("Answer: $6.708 billion\nAnswer: $5.782 billion") == "$5.782 billion"


def test_missing_answer_line_gives_none():
    assert read_answer_line("UPS earned $5.782 billion in 2024.") is None


def test_long_minus_becomes_a_normal_minus():
    assert read_answer_line("Answer: \u22122.4%") == "-2.4%"


# Reading dollars and percentages


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("$1.154 trillion", 1_154_000_000_000),
        ("$5.782 billion", 5_782_000_000),
        ("$5,782 million", 5_782_000_000),
        ("$5,782,000,000", 5_782_000_000),
        ("$5.782 Billion", 5_782_000_000),
        ("In 2024 UPS earned $5.782 billion.", 5_782_000_000),
        ("-$11.817 billion", -11_817_000_000),
        ("$-11.817 billion", -11_817_000_000),
    ],
)
def test_reads_dollars(text, expected):
    assert read_dollars(text) == pytest.approx(expected)


def test_number_without_dollar_sign_is_not_read():
    assert read_dollars("5,782") is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [("31.3%", 31.3), ("31%", 31), ("-2.42 percentage points", -2.42), ("I cannot tell", None)],
)
def test_reads_percent(text, expected):
    assert read_percent(text) == expected


# Comparing with the gold answer


def test_rounded_dollars_match():
    assert dollars_match(101_200_000_000, 101_175_000_000)


def test_pfizer_first_reported_revenue_does_not_match_the_newest():
    assert not dollars_match(100_330_000_000, 101_175_000_000)
    assert not dollars_match(41_908_000_000, 41_651_000_000)


def test_loss_matches_itself_but_not_the_same_profit():
    assert dollars_match(-11_817_000_000, -11_817_000_000)
    assert not dollars_match(11_817_000_000, -11_817_000_000)


def test_percent_needs_one_decimal():
    assert percent_match(31.3, 31.34)
    assert not percent_match(31, 31.34)


def test_percent_sign_matters():
    assert percent_match(-2.4, -2.42)
    assert not percent_match(2.4, -2.42)


@pytest.mark.parametrize(
    ("text", "gold"),
    [
        ("Goldman", "Goldman Sachs"),
        ("GOLDMAN SACHS GROUP INC", "Goldman Sachs"),
        ("UPS", "United Parcel Service"),
        ("Google", "Alphabet"),
    ],
)
def test_other_ways_to_write_a_company_match(text, gold):
    assert company_match(text, gold)


def test_wrong_company_does_not_match():
    assert not company_match("JPMorgan", "Goldman Sachs")


def test_unknown_gold_company_raises():
    with pytest.raises(ValueError, match="Unknown company name"):
        company_match("Walmart", "Walmart")


def test_phrases_match_in_any_case_and_cannot_be_swapped():
    assert phrase_match("Not available", "unanswerable")
    assert not phrase_match("NOT AVAILABLE", "ambiguous")
    assert not phrase_match("NEED CLARIFICATION", "unanswerable")


def test_phrase_for_a_type_without_one_raises():
    with pytest.raises(ValueError, match="Unknown question type"):
        phrase_match("NOT AVAILABLE", "lookup")


# The whole reply


@pytest.mark.parametrize(
    ("reply", "row", "expected"),
    [
        ("It fell from $6.708 billion.\nAnswer: $5.782 billion", UPS_NET_INCOME, True),
        ("It fell to $5.782 billion.\nAnswer: $6.708 billion", UPS_NET_INCOME, False),
        ("UPS earned $5.782 billion.", UPS_NET_INCOME, False),
        ("Answer: NOT AVAILABLE", UPS_NET_INCOME, False),
        ("In 2023 it was lower.\nAnswer: 31.3%", JPMORGAN_MARGIN, True),
        ("Answer: NOT AVAILABLE", JPMORGAN_MARGIN, False),
        ("It beat JPMorgan.\nAnswer: Goldman", FASTER_GROWTH, True),
        ("It beat Goldman Sachs.\nAnswer: JPMorgan", FASTER_GROWTH, False),
        ("Answer: NOT AVAILABLE", UNANSWERABLE, True),
        ("Answer: $5.782 billion", UNANSWERABLE, False),
        ("Revenue or net income?\nAnswer: NEED CLARIFICATION", AMBIGUOUS, True),
        ("Answer: NOT AVAILABLE", AMBIGUOUS, False),
    ],
)
def test_is_correct(reply, row, expected):
    assert is_correct(reply, row) is expected


def test_unknown_unit_raises():
    with pytest.raises(ValueError, match="Unknown unit"):
        is_correct("Answer: 5", {"type": "lookup", "unit": "USDD", "answer": "5"})


# The gold set file


def test_gold_set_ids_and_questions_are_unique():
    rows = read_gold_set()
    assert len({row["id"] for row in rows}) == len(rows)
    assert len({row["question"] for row in rows}) == len(rows)


def test_gold_set_company_answers_are_in_company_names():
    answers = {row["answer"] for row in read_gold_set() if row["unit"] == "company"}
    assert answers <= COMPANY_NAMES.keys()


def test_every_gold_answer_scores_as_correct():
    for row in read_gold_set():
        if row["type"] in EXPECTED_PHRASES:
            answer = EXPECTED_PHRASES[row["type"]]
        elif row["unit"] == "USD":
            amount = float(row["answer"])
            sign = "-" if amount < 0 else ""
            answer = f"{sign}${abs(amount) / 1_000_000:,.0f} million"
        elif row["unit"] == "company":
            answer = row["answer"]
        else:
            answer = f"{float(row['answer']):.1f}%"
        assert is_correct(f"Answer: {answer}", row), f"row {row['id']}: {answer}"
