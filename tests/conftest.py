"""Shared spec fragments for the unit tests."""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "telecom" / "spec.yaml"


def write_spec(path: Path, payload: dict) -> Path:
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    return path


def base_spec() -> dict:
    return {
        "meta": {
            "title": "Unit deck",
            "author": "Test",
            "date": "2026-03-01",
            "audience": "A planning team",
            "classification": "Internal — fictional",
        },
        "storyline": {
            "governing_thought": "The unit deck shows that the sample metric stays at ten dollars.",
            "sections": [{"id": "main", "title": "Main", "intent": "Show one number"}],
        },
        "evidence": [{"tag": "EV", "source": "Unit source", "date": "2026-01-01"}],
        "metrics": [
            {
                "id": "sample",
                "name": "Sample",
                "value": 10,
                "unit": "USD",
                "source": "Unit source",
                "evidence_tag": "EV",
            }
        ],
        "ledger": [
            {
                "id": "k1",
                "statement": "The sample stays at ten.",
                "load_bearing": True,
                "confidence": 0.8,
                "evidence_tag": "EV",
                "test": "Recount the sample.",
                "killer": False,
            }
        ],
        "slides": [
            {"id": "title", "layout": "title", "action_title": "Unit deck"},
            {
                "id": "body",
                "layout": "bullets",
                "section": "main",
                "action_title": "The sample value is $10.",
                "bullets": ["The sample value is $10."],
                "sources": ["Unit source"],
                "relies_on": {"metrics": ["sample"]},
                "claims": [
                    {
                        "id": "c1",
                        "text": "The sample is $10.",
                        "evidence_tags": ["EV"],
                        "ledger_ids": ["k1"],
                        "metric_refs": ["sample"],
                    }
                ],
            },
        ],
    }
