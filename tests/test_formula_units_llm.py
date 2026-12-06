from __future__ import annotations

import pytest

from deckcheck.formula import FormulaError, eval_formula
from deckcheck.llm import UnavailableLLM, draft_action_title, draft_bullets
from deckcheck.units import UnitError, convert


class ScriptedClient:
    def __init__(self, response: str) -> None:
        self.response = response
        self.purposes: list[str] = []

    def complete(self, prompt: str, *, purpose: str) -> str:
        self.purposes.append(purpose)
        assert "do not invent" in prompt.casefold() or "Do not invent" in prompt or "do not invent figures" in prompt.casefold()
        return self.response


def test_formula_arithmetic_and_rejection():
    assert eval_formula("homes * takeup * (arpu - cts) * 12", {"homes": 10, "takeup": 0.5, "arpu": 4, "cts": 2}) == 120
    assert eval_formula("abs(min(a, b) - max(a, b))", {"a": 1, "b": 3}) == 2
    with pytest.raises(FormulaError):
        eval_formula("__import__('os').system('echo hi')", {})
    with pytest.raises(FormulaError):
        eval_formula("value.real", {"value": 1})
    with pytest.raises(FormulaError, match="division by zero"):
        eval_formula("a / b", {"a": 1, "b": 0})
    with pytest.raises(FormulaError, match="unknown name"):
        eval_formula("missing + 1", {})


def test_unit_conversion():
    assert convert(46, "USD/line/month", "USD/line/year") == pytest.approx(552)
    assert convert(62, "$/line/month", "USD/line/year") == pytest.approx(744)
    assert convert(0.28, "fraction", "percent") == pytest.approx(28)
    assert convert(28, "percent", "fraction") == pytest.approx(0.28)
    with pytest.raises(UnitError):
        convert(1, "USD", "home")


def test_draft_is_offline_unless_a_client_is_passed():
    offline = draft_action_title(["peer cost is $18 lower"], audience="planning")
    assert offline.endswith(".")
    assert "18" in offline
    assert draft_action_title([]) == "State the takeaway in one sentence."
    bullets = draft_bullets(["First fact.", "Second fact."], max_bullets=1)
    assert bullets == ["First fact."]
    client = ScriptedClient("Take-up has to clear 30 percent.")
    drafted = draft_action_title(["take-up is 28 percent"], client=client)
    assert drafted == "Take-up has to clear 30 percent."
    assert client.purposes == ["action_title"]
    with pytest.raises(Exception, match="No LLM"):
        UnavailableLLM().complete("x", purpose="judgment")
