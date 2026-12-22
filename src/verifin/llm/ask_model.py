"""Ask a question to the language model and return the answer and save the results in cache."""

import hashlib
import json
from pathlib import Path

import anthropic
import duckdb

PRICES = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
}

LONG_PROMPT_PRICES = {
    "claude-haiku-5-5": (0.50, 2.50),
    "claude-sonnet-5-5": (2.00, 10.00),
}

LONG_PROMPT_TOKENS = 100_000

BUDGET_DOLLARS = 20.0


def create_tables(con: duckdb.DuckDBPyConnection) -> None:
    """Create the tables to store the questions and answers."""
    con.execute("""
        CREATE TABLE IF NOT EXISTS answers (
            key VARCHAR PRIMARY KEY,
            answer VARCHAR NOT NULL,
            created_at TIMESTAMP NOT NULL
        )
    """)

    con.execute("""
        CREATE TABLE IF NOT EXISTS calls (
            key VARCHAR NOT NULL,
            model VARCHAR NOT NULL,
            stop_reason VARCHAR NOT NULL,
            input_tokens INTEGER NOT NULL,
            output_tokens INTEGER NOT NULL,
            thinking_tokens INTEGER NOT NULL,
            cost_dollars DOUBLE NOT NULL,
            called_at TIMESTAMP NOT NULL
        )
    """)


def make_key(
    model: str, system: str | None, max_tokens: int, template_version: str, prompt: str
) -> str:
    """Make a unique key for the question and model parameters."""
    key_data = {
        "model": model,
        "system": system,
        "max_tokens": max_tokens,
        "template_version": template_version,
        "prompt": prompt,
    }
    key_json = json.dumps(key_data, sort_keys=True)
    key_hash = hashlib.sha256(key_json.encode()).hexdigest()
    return key_hash


def get_cached_answer(con: duckdb.DuckDBPyConnection, key: str) -> str | None:
    """Get the cached answer for the given key, or None if not found."""
    result = con.execute("SELECT answer FROM answers WHERE key = ?", [key]).fetchone()
    return result[0] if result else None


def save_answer(con: duckdb.DuckDBPyConnection, key: str, answer: str) -> None:
    """Save the answer for the given key."""
    con.execute(
        "INSERT OR REPLACE INTO answers (key, answer, created_at) VALUES (?, ?, CURRENT_TIMESTAMP)",
        [key, answer],
    )


def open_cache(path: str = ".cache/model_calls.duckdb") -> duckdb.DuckDBPyConnection:
    """Open the cache database, creating its folder and tables if needed."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(path)
    create_tables(con)
    return con


def compute_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """Compute the cost of the API call in dollars, for short and long prompts."""
    if input_tokens > LONG_PROMPT_TOKENS:
        input_price, output_price = LONG_PROMPT_PRICES[model]
    else:
        input_price, output_price = PRICES[model]
    cost = input_tokens * input_price / 1_000_000 + output_tokens * output_price / 1_000_000
    return cost


def log_call(
    con: duckdb.DuckDBPyConnection,
    key: str,
    model: str,
    stop_reason: str,
    input_tokens: int,
    output_tokens: int,
    thinking_tokens: int,
) -> None:
    """Log the API call details in the calls table."""
    cost_dollars = compute_cost(model, input_tokens, output_tokens)
    con.execute(
        """
        INSERT INTO calls (
        key, model, stop_reason, input_tokens, output_tokens,
        thinking_tokens, cost_dollars, called_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """,
        [key, model, stop_reason, input_tokens, output_tokens, thinking_tokens, cost_dollars],
    )


def spent_dollars(con: duckdb.DuckDBPyConnection) -> float:
    """Return the total dollars spent on API calls."""
    return con.execute("SELECT COALESCE(SUM(cost_dollars), 0) FROM calls").fetchone()[0]


def ask_model(
    con: duckdb.DuckDBPyConnection,
    client: anthropic.Anthropic,
    prompt: str,
    template_version: str,
    system: str | None = None,
    max_tokens: int = 1000,
    model: str = "claude-haiku-5-5",
) -> str:
    """Ask the model a question; return a cached answer if there is one. Log every real call."""
    key = make_key(model, system, max_tokens, template_version, prompt)
    cached_answer = get_cached_answer(con, key)
    if cached_answer is not None:
        return cached_answer
    spent = spent_dollars(con)
    if spent >= BUDGET_DOLLARS:
        raise RuntimeError(f"Budget exceeded: spent ${spent:.2f}, limit ${BUDGET_DOLLARS:.2f}")
    messages = [{"role": "user", "content": prompt}]
    response = client.messages.create(
        model=model,
        messages=messages,
        max_tokens=max_tokens,
        system=system if system else anthropic.omit,
    )
    log_call(
        con,
        key,
        model,
        response.stop_reason,
        response.usage.input_tokens,
        response.usage.output_tokens,
        response.usage.output_tokens_details.thinking_tokens,
    )
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"Model stopped early: {response.stop_reason}")
    answer = "".join(block.text for block in response.content if block.type == "text")
    save_answer(con, key, answer)
    return answer
