from __future__ import annotations

from deckcheck.lexicon import load_lexicon
from deckcheck.prose import autofix_spec, autofix_text, lint_prose, prose_penalty_score
from deckcheck.spec import load_spec
from tests.conftest import base_spec, write_spec


def test_autofix_and_custom_lexicon(tmp_path):
    lexicon = load_lexicon(None)
    text, notes = autofix_text("We utilize data in order to win.", lexicon)
    assert text == "We use data to win."
    assert len(notes) == 2

    custom = tmp_path / "lexicon.yaml"
    custom.write_text(
        "llm_isms:\n  - pattern: '\\bfnord\\b'\n    message: Do not say fnord.\n    severity: fail\n",
        encoding="utf-8",
    )
    merged = load_lexicon(custom)
    payload = base_spec()
    payload["meta"]["lexicon"] = str(custom)
    payload["slides"][1]["action_title"] = "The sample contains a fnord value."
    payload["slides"][1]["bullets"] = ["The sample contains a fnord and nothing else numeric."]
    loaded = load_spec(write_spec(tmp_path / "deck.yaml", payload))
    findings, _score = lint_prose(loaded.spec, merged)
    assert any(item.check_id == "PROSE-LLM" and "fnord" in item.message for item in findings)
    assert not any("utilize" in item.message.casefold() for item in findings)

    fixed, applied = autofix_spec(loaded.spec, lexicon)
    assert fixed.slides[1].action_title == loaded.spec.slides[1].action_title
    assert applied == []


def test_dirty_slide_scores_below_a_plain_one(tmp_path):
    lexicon = load_lexicon(None)
    plain = base_spec()
    plain["storyline"]["governing_thought"] = (
        "The unit deck shows that the sample metric stays at ten dollars per line."
    )
    dirty = base_spec()
    dirty["slides"][1]["action_title"] = "We leverage a seamless paradigm to unlock holistic synergies today."
    dirty["slides"][1]["bullets"] = [
        "It's important to note that we must delve into the landscape and utilize robust solutions in order to empower stakeholders."
    ]
    plain_findings, plain_slop = lint_prose(load_spec(write_spec(tmp_path / "plain.yaml", plain)).spec, lexicon)
    dirty_findings, dirty_slop = lint_prose(load_spec(write_spec(tmp_path / "dirty.yaml", dirty)).spec, lexicon)
    assert prose_penalty_score(dirty_findings, dirty_slop) < prose_penalty_score(plain_findings, plain_slop)
    assert any(item.check_id == "PROSE-PASSIVE" or item.check_id == "PROSE-LLM" for item in dirty_findings)
    assert any(item.check_id == "PROSE-PROSELINT" and item.status == "warn" for item in dirty_findings)
    assert any(item.check_id == "PROSE-READABILITY" for item in plain_findings)
    assert dirty_slop is not None and dirty_slop < 60
