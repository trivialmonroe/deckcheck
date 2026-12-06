"""Deckcheck: deterministic executive-deck build, lint, and analysis validation.

An optional LLM can draft prose. Every number, source, and layout check runs
in plain Python and works with no API key.
"""

from __future__ import annotations

from deckcheck.llm import LLMClient, draft_action_title, draft_bullets
from deckcheck.pipeline import build, lint_target, validate_target
from deckcheck.spec import DeckSpec, LoadedDeck, load_spec
from deckcheck.store import BenchmarkStore
from deckcheck.version import __version__

__all__ = [
    "BenchmarkStore",
    "DeckSpec",
    "LLMClient",
    "LoadedDeck",
    "__version__",
    "build",
    "draft_action_title",
    "draft_bullets",
    "lint_target",
    "load_spec",
    "validate_target",
]
