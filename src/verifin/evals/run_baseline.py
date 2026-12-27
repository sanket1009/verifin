"""Run the single-call baseline: ask the model each gold set question once and score the reply."""

import csv
import sys
from pathlib import Path

import anthropic
import duckdb

from verifin.evals.open_book import build_prompt
from verifin.evals.scoring import is_correct
from verifin.llm.ask_model import ask_model, open_cache

TEMPLATE_VERSION = "closed-book-v1"

MAX_TOKENS = 4000

GOLD_SET = "reference/gold_set.csv"
DATABASE = "data/verifin.duckdb"


def read_gold_set() -> list[dict]:
    """Return the gold set rows as dictionaries."""
    with open(GOLD_SET, newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def run_question(
    con: duckdb.DuckDBPyConnection, client: anthropic.Anthropic, system: str, row: dict
) -> dict:
    """Ask the model one gold set question and return its reply and whether it was correct."""
    reply = ask_model(
        con=con,
        client=client,
        prompt=row["prompt"],
        template_version=TEMPLATE_VERSION,
        system=system,
        max_tokens=MAX_TOKENS,
    )
    correct = is_correct(reply, row)
    return {
        "id": row["id"],
        "type": row["type"],
        "reply": reply,
        "correct": correct,
    }


def run_baseline(
    con: duckdb.DuckDBPyConnection, client: anthropic.Anthropic, system: str, rows: list[dict]
) -> list[dict]:
    """Ask the model every question in rows and return one result per question."""
    results = []
    for row in rows:
        try:
            result = run_question(con, client, system, row)
        except (RuntimeError, anthropic.APIError) as error:
            result = {
                "id": row["id"],
                "type": row["type"],
                "reply": f"Error: {error}",
                "correct": False,
            }
        results.append(result)
        print(result["id"], result["correct"])
    return results


def main() -> None:
    """Run the baseline on the entire gold set and save and print the results."""
    book = sys.argv[1]
    ids = sys.argv[2:]
    data = duckdb.connect(DATABASE, read_only=True)
    system = Path(f"src/verifin/prompts/baseline_{book}_book.md").read_text(encoding="utf-8")
    rows = read_gold_set()
    if ids:
        rows = [row for row in rows if row["id"] in ids]
    for row in rows:
        if book == "open":
            row["prompt"] = build_prompt(data, row)
        else:
            row["prompt"] = row["question"]
    con = open_cache()
    client = anthropic.Client()
    results = run_baseline(con, client, system, rows)
    save_results(results, f"results/baseline_{book}_book.csv")
    print_scores(results)


def print_scores(results: list[dict]) -> None:
    """Print how many replies were correct for each question type."""
    types = sorted({result["type"] for result in results})
    for question_type in types:
        group = [result for result in results if result["type"] == question_type]
        right = sum(result["correct"] for result in group)
        print(f"{question_type}: {right} of {len(group)}")


def save_results(results: list[dict], path: str) -> None:
    """Save the results to a CSV file, one row per question."""
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["id", "type", "correct", "reply"])
        writer.writeheader()
        writer.writerows(results)


if __name__ == "__main__":
    main()
