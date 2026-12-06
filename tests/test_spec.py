from __future__ import annotations

import json

import pytest

from deckcheck.models import DeckcheckError
from deckcheck.spec import DeckSpec, dump_spec, load_spec
from tests.conftest import base_spec, write_spec


def test_yaml_and_json_roundtrip(tmp_path):
    yaml_path = write_spec(tmp_path / "deck.yaml", base_spec())
    loaded = load_spec(yaml_path)
    assert loaded.spec.meta.title == "Unit deck"
    assert loaded.spec.slides[1].bullets[0].text.startswith("The sample")
    json_path = tmp_path / "deck.json"
    json_path.write_text(json.dumps(loaded.spec.model_dump(mode="json", by_alias=True)), encoding="utf-8")
    again = load_spec(json_path)
    assert again.spec.metrics[0].value == 10
    dumped = tmp_path / "back.yaml"
    dump_spec(again.spec, dumped)
    assert load_spec(dumped).spec.slides[1].sources[0].label == "Unit source"


def test_unknown_field_and_missing_file(tmp_path):
    payload = base_spec()
    payload["not_a_field"] = True
    path = write_spec(tmp_path / "bad.yaml", payload)
    with pytest.raises(DeckcheckError, match="failed spec validation"):
        load_spec(path)
    with pytest.raises(DeckcheckError, match="not found"):
        load_spec(tmp_path / "missing.yaml")


def test_duplicate_slide_id(tmp_path):
    payload = base_spec()
    payload["slides"][1]["id"] = "title"
    path = write_spec(tmp_path / "dup.yaml", payload)
    with pytest.raises(DeckcheckError, match="duplicate slide"):
        load_spec(path)


def test_schema_export_mentions_action_title():
    schema = DeckSpec.model_json_schema()
    assert "action_title" in json.dumps(schema)
