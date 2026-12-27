"""Tests for the baseline runner, with a fake client so nothing is sent to Anthropic."""

import csv
from types import SimpleNamespace

import anthropic
import duckdb
import pytest

from verifin.evals import run_baseline as runner
from verifin.evals.run_baseline import print_scores, run_baseline, run_question, save_results
from verifin.llm.ask_model import create_tables

RULES = "End every reply with one Answer: line."
ROW = {
    "id": "18",
    "type": "calculated",
    "question": "What was JPMorgan's net margin in 2023?",
    "prompt": "What was JPMorgan's net margin in 2023?",
    "answer": "31.34",
    "unit": "percent",
}


THREE_ROWS = [{**ROW, "id": str(n), "prompt": f"Question {n}?"} for n in (1, 2, 3)]


class FakeClient:
    """Stands in for anthropic.Anthropic(): gives a fixed reply and records what was sent.

    When the question is fail_on, it raises error, or cuts the reply off if there is no error.
    """

    def __init__(self, reply, fail_on=None, error=None):
        self.reply = reply
        self.fail_on = fail_on
        self.error = error
        self.calls = []
        self.messages = SimpleNamespace(create=self.create)

    def create(self, **kwargs):
        self.calls.append(kwargs)
        fails = kwargs["messages"][0]["content"] == self.fail_on
        if fails and self.error:
            raise self.error
        return SimpleNamespace(
            stop_reason="max_tokens" if fails else "end_turn",
            content=[SimpleNamespace(type="text", text=self.reply)],
            usage=SimpleNamespace(
                input_tokens=300,
                output_tokens=50,
                output_tokens_details=SimpleNamespace(thinking_tokens=0),
            ),
        )


def new_cache():
    """An empty cache in memory, so tests never touch the real cache file."""
    con = duckdb.connect()
    create_tables(con)
    return con


# One question


def test_right_reply_is_returned_and_marked_correct():
    reply = "49,552 / 158,104 = 0.3134\nAnswer: 31.34%"
    result = run_question(new_cache(), FakeClient(reply), RULES, ROW)
    assert result == {"id": "18", "type": "calculated", "reply": reply, "correct": True}


def test_wrong_reply_is_marked_wrong():
    result = run_question(new_cache(), FakeClient("Answer: 29.8%"), RULES, ROW)
    assert result["correct"] is False


def test_sends_the_prompt_and_rules_but_never_the_gold_answer():
    client = FakeClient("Answer: 31.34%")
    run_question(new_cache(), client, RULES, ROW)
    sent = client.calls[0]
    assert sent["messages"] == [{"role": "user", "content": ROW["prompt"]}]
    assert sent["system"] == RULES
    assert ROW["answer"] not in str(sent)


# The whole run


def test_every_question_gets_a_result_in_order():
    results = run_baseline(new_cache(), FakeClient("Answer: 31.34%"), RULES, THREE_ROWS)
    assert [result["id"] for result in results] == ["1", "2", "3"]
    assert all(result["correct"] for result in results)


def test_cut_off_reply_is_recorded_and_the_run_continues():
    client = FakeClient("Answer: 31.34%", fail_on="Question 2?")
    results = run_baseline(new_cache(), client, RULES, THREE_ROWS)
    assert [result["correct"] for result in results] == [True, False, True]
    assert results[1] == {
        "id": "2",
        "type": "calculated",
        "reply": "Error: Model stopped early: max_tokens",
        "correct": False,
    }


def test_dropped_connection_is_recorded_and_the_run_continues():
    error = anthropic.APIConnectionError(request=None)
    client = FakeClient("Answer: 31.34%", fail_on="Question 2?", error=error)
    results = run_baseline(new_cache(), client, RULES, THREE_ROWS)
    assert [result["correct"] for result in results] == [True, False, True]
    assert results[1]["reply"].startswith("Error: ")


def test_a_bug_in_our_own_code_stops_the_run():
    rows = [{**ROW, "unit": "bananas"}]
    with pytest.raises(ValueError, match="Unknown unit"):
        run_baseline(new_cache(), FakeClient("Answer: 31.34%"), RULES, rows)


# Scores and the results file

RESULTS = [
    {"id": "1", "type": "lookup", "reply": "It fell, then rose.\n\nAnswer: 5%", "correct": True},
    {"id": "2", "type": "calculated", "reply": "Answer: 7%", "correct": True},
    {"id": "3", "type": "lookup", "reply": 'The "net" figure.\nAnswer: 9%', "correct": False},
    {"id": "4", "type": "lookup", "reply": "Answer: 2%", "correct": True},
]


def test_scores_are_counted_for_each_type(capsys):
    print_scores(RESULTS)
    assert capsys.readouterr().out == "calculated: 1 of 1\nlookup: 2 of 3\n"


def test_saved_results_read_back_the_same(tmp_path, monkeypatch):
    path = tmp_path / "results.csv"
    monkeypatch.setattr(runner, "RESULTS_FILE", path)
    save_results(RESULTS)
    with path.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert rows == [{**result, "correct": str(result["correct"])} for result in RESULTS]
