from types import SimpleNamespace

import anthropic
import duckdb
import pytest

from verifin.llm.ask_model import (
    ask_model,
    compute_cost,
    create_tables,
    log_call,
    make_key,
    open_cache,
)

ANSWER = "A 10-K is an annual report."
QUESTION = "In one sentence, what is a 10-K?"


class FakeMessages:
    """Stands in for client.messages: records each create() call, never calls Anthropic."""

    def __init__(self, stop_reason, content):
        self.stop_reason = stop_reason
        self.content = content
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            stop_reason=self.stop_reason,
            content=self.content,
            usage=SimpleNamespace(
                input_tokens=22,
                output_tokens=74,
                output_tokens_details=SimpleNamespace(thinking_tokens=0),
            ),
        )


class FakeClient:
    """Stands in for anthropic.Anthropic(): always gives the same reply, for free."""

    def __init__(self, stop_reason="end_turn", content=None):
        if content is None:
            content = [SimpleNamespace(type="text", text=ANSWER)]
        self.messages = FakeMessages(stop_reason, content)


def new_cache():
    """An empty cache in memory, so tests never touch the real cache file."""
    con = duckdb.connect()
    create_tables(con)
    return con


def count_rows(con, table):
    return con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


# 1. The key


def test_same_inputs_give_the_same_key():
    first = make_key("claude-haiku-5-5", None, 1000, "v1", QUESTION)
    second = make_key("claude-haiku-5-5", None, 1000, "v1", QUESTION)
    assert first == second
    assert len(first) == 64


def test_each_input_changes_the_key():
    base = make_key("claude-haiku-5-5", None, 1000, "v1", QUESTION)
    assert make_key("claude-sonnet-5-5", None, 1000, "v1", QUESTION) != base
    assert make_key("claude-haiku-5-5", "Be brief.", 1000, "v1", QUESTION) != base
    assert make_key("claude-haiku-5-5", None, 500, "v1", QUESTION) != base
    assert make_key("claude-haiku-5-5", None, 1000, "v2", QUESTION) != base
    assert make_key("claude-haiku-5-5", None, 1000, "v1", "What is a 10-Q?") != base


# 2. The cache


def test_second_ask_uses_the_cache():
    con = new_cache()
    client = FakeClient()

    first = ask_model(con, client, QUESTION, template_version="v1")
    second = ask_model(con, client, QUESTION, template_version="v1")

    assert first == ANSWER
    assert second == ANSWER
    assert len(client.messages.calls) == 1
    assert count_rows(con, "answers") == 1
    assert count_rows(con, "calls") == 1


def test_new_template_version_asks_again():
    con = new_cache()
    client = FakeClient()

    ask_model(con, client, QUESTION, template_version="v1")
    ask_model(con, client, QUESTION, template_version="v2")

    assert len(client.messages.calls) == 2


def test_cache_survives_closing_the_file(tmp_path):
    path = str(tmp_path / "cache" / "model_calls.duckdb")

    con = open_cache(path)
    ask_model(con, FakeClient(), QUESTION, template_version="v1")
    con.close()

    con = open_cache(path)
    client = FakeClient()
    answer = ask_model(con, client, QUESTION, template_version="v1")

    assert answer == ANSWER
    assert len(client.messages.calls) == 0


# 3. What is sent to the model


def test_system_prompt_is_sent_only_when_given():
    con = new_cache()
    client = FakeClient()

    ask_model(con, client, QUESTION, template_version="v1")
    ask_model(con, client, QUESTION, template_version="v1", system="Be brief.")

    without_system, with_system = client.messages.calls
    assert without_system["system"] is anthropic.omit
    assert with_system["system"] == "Be brief."
    assert with_system["messages"] == [{"role": "user", "content": QUESTION}]


# 4. Reading the reply


def test_thinking_blocks_are_left_out_of_the_answer():
    con = new_cache()
    content = [
        SimpleNamespace(type="thinking", thinking="The user wants a definition."),
        SimpleNamespace(type="text", text=ANSWER),
    ]
    answer = ask_model(con, FakeClient(content=content), QUESTION, template_version="v1")
    assert answer == ANSWER


def test_cut_off_answer_is_logged_but_not_cached():
    con = new_cache()
    client = FakeClient(stop_reason="max_tokens")

    with pytest.raises(RuntimeError, match="max_tokens"):
        ask_model(con, client, QUESTION, template_version="v1")

    assert count_rows(con, "calls") == 1
    assert count_rows(con, "answers") == 0

    with pytest.raises(RuntimeError, match="max_tokens"):
        ask_model(con, client, QUESTION, template_version="v1")

    assert len(client.messages.calls) == 2


# 5. Cost and budget


def test_cost_uses_normal_prices_up_to_100k_input_tokens():
    assert compute_cost("claude-haiku-5-5", 22, 74) == pytest.approx(0.0000392)
    assert compute_cost("claude-sonnet-5-5", 22, 74) == pytest.approx(0.000784)
    assert compute_cost("claude-haiku-5-5", 100_000, 0) == pytest.approx(0.01)


def test_cost_uses_long_prompt_prices_over_100k_input_tokens():
    assert compute_cost("claude-haiku-5-5", 150_000, 1_000) == pytest.approx(0.0775)


def test_budget_stops_new_calls():
    con = new_cache()
    # 2 million Sonnet output tokens cost exactly $20, the whole budget.
    log_call(con, "earlier", "claude-sonnet-5-5", "end_turn", 0, 2_000_000, 0)
    client = FakeClient()

    with pytest.raises(RuntimeError, match="Budget exceeded"):
        ask_model(con, client, QUESTION, template_version="v1")

    assert len(client.messages.calls) == 0


def test_cached_answers_still_work_over_budget():
    con = new_cache()
    ask_model(con, FakeClient(), QUESTION, template_version="v1")
    log_call(con, "earlier", "claude-sonnet-5-5", "end_turn", 0, 2_000_000, 0)
    client = FakeClient()

    answer = ask_model(con, client, QUESTION, template_version="v1")

    assert answer == ANSWER
    assert len(client.messages.calls) == 0
