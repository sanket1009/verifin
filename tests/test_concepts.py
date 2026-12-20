"""Checks on reference/concepts.csv, the list of which tags mean each concept."""

import csv
import re
from collections import defaultdict
from pathlib import Path

CONCEPTS_CSV = Path(__file__).parent.parent / "reference" / "concepts.csv"
HEADER = ["concept", "rank", "formula", "note"]

# Concept names are lowercase with underscores (gross_profit); tags start with a capital.
CONCEPT_NAME = re.compile(r"\b[a-z][a-z_]*\b")


def read_concepts_csv():
    with CONCEPTS_CSV.open(newline="") as f:
        return list(csv.reader(f))


def find_bad_widths(rows):
    """Rows that do not have exactly 4 columns, as (line number, row)."""
    return [(line, row) for line, row in enumerate(rows, start=2) if len(row) != 4]


def find_bad_ranks(rows):
    """Concepts whose ranks are not 1, 2, 3, ... with no gaps or repeats."""
    ranks = defaultdict(list)
    for concept, rank, _formula, _note in rows:
        ranks[concept].append(int(rank))
    return {
        concept: found
        for concept, found in ranks.items()
        if sorted(found) != list(range(1, len(found) + 1))
    }


def concept_references(rows):
    """For each concept, the concept names its formulas use."""
    references = defaultdict(set)
    for concept, _rank, formula, _note in rows:
        references[concept] |= set(CONCEPT_NAME.findall(formula))
    return references


def find_unknown_concepts(rows):
    """Concept names used in a formula that are not defined in the file."""
    defined = {row[0] for row in rows}
    return {
        concept: sorted(used - defined)
        for concept, used in concept_references(rows).items()
        if used - defined
    }


def find_loops(rows):
    """Concepts whose formulas lead back to themselves, directly or through others."""
    references = concept_references(rows)

    def leads_back_to(start, current, visited):
        for next_concept in references.get(current, set()):
            if next_concept == start:
                return True
            if next_concept not in visited:
                visited.add(next_concept)
                if leads_back_to(start, next_concept, visited):
                    return True
        return False

    return sorted(concept for concept in references if leads_back_to(concept, concept, set()))


# The real file


def test_header():
    assert read_concepts_csv()[0] == HEADER


def test_real_file_has_no_problems():
    rows = read_concepts_csv()[1:]
    assert find_bad_widths(rows) == []
    assert find_bad_ranks(rows) == {}
    assert find_unknown_concepts(rows) == {}
    assert find_loops(rows) == []


# Each check catches the mistake it is meant to catch


def test_catches_a_comma_in_a_note():
    rows = [["equity", "1", "StockholdersEquity", "excludes minority owners", "see note"]]
    assert find_bad_widths(rows) == [(2, rows[0])]


def test_catches_repeated_and_missing_ranks():
    rows = [
        ["revenue", "1", "Revenues", ""],
        ["revenue", "2", "RevenueFromContractWithCustomerExcludingAssessedTax", ""],
        ["revenue", "2", "RevenueFromContractWithCustomerIncludingAssessedTax", ""],
        ["cash", "1", "CashAndCashEquivalentsAtCarryingValue", ""],
        ["cash", "3", "Cash", ""],
    ]
    assert find_bad_ranks(rows) == {"revenue": [1, 2, 2], "cash": [1, 3]}


def test_catches_a_misspelled_concept_name():
    rows = [
        ["revenue", "1", "Revenues", ""],
        ["cost_of_revenue", "1", "CostOfRevenue", ""],
        ["gross_profit", "1", "revenu - cost_of_revenue", ""],
    ]
    assert find_unknown_concepts(rows) == {"gross_profit": ["revenu"]}


def test_catches_a_loop():
    rows = [
        ["revenue", "1", "Revenues", ""],
        ["revenue", "2", "gross_profit + cost_of_revenue", ""],
        ["cost_of_revenue", "1", "CostOfRevenue", ""],
        ["gross_profit", "1", "revenue - cost_of_revenue", ""],
    ]
    assert find_loops(rows) == ["gross_profit", "revenue"]


def test_tags_are_not_mistaken_for_concepts():
    rows = [["total_liabilities", "1", "LiabilitiesAndStockholdersEquity - StockholdersEquity", ""]]
    assert concept_references(rows) == {"total_liabilities": set()}
