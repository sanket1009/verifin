"""Run the single-call baseline: ask the model each gold set question once and score the reply."""

import anthropic
import duckdb

from verifin.evals.scoring import is_correct
from verifin.llm.ask_model import ask_model

TEMPLATE_VERSION = "closed-book-v1"

MAX_TOKENS = 4000


def run_question(
    con: duckdb.DuckDBPyConnection, client: anthropic.Anthropic, system: str, row: dict
) -> dict:
    """Ask the model one gold set question and return its reply and whether it was correct."""
    reply = ask_model(
        con=con,
        client=client,
        prompt=row["question"],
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
    return results
