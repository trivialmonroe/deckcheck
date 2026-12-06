"""Load the packaged prose lexicon and an optional team override."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from deckcheck.models import DeckcheckError

_CATEGORY_CHECKS = {
    "llm_isms": "PROSE-LLM",
    "fillers": "PROSE-FILLER",
    "hedges": "PROSE-HEDGE",
    "buzzwords": "PROSE-BUZZ",
    "vague_quantifiers": "PROSE-VAGUE",
}


class LexiconRule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pattern: str
    message: str
    replacement: str | None = None
    autofix: bool = False
    severity: str = "warn"
    check_id: str = "PROSE-LLM"


class LexiconLimits(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_bullet_words: int = 22
    warn_bullet_words: int = 16
    max_title_words: int = 28
    warn_title_words: int = 22
    readability_warn_grade: float = 13
    readability_fail_grade: float = 16
    min_words_for_readability: int = 40


class LexiconFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limits: LexiconLimits = Field(default_factory=LexiconLimits)
    llm_isms: list[LexiconRule] = Field(default_factory=list)
    fillers: list[LexiconRule] = Field(default_factory=list)
    hedges: list[LexiconRule] = Field(default_factory=list)
    buzzwords: list[LexiconRule] = Field(default_factory=list)
    vague_quantifiers: list[LexiconRule] = Field(default_factory=list)
    passive_participles: list[str] = Field(default_factory=list)


@dataclass(frozen=True)
class CompiledRule:
    check_id: str
    pattern: re.Pattern[str]
    message: str
    replacement: str | None
    autofix: bool
    severity: str
    source: str


@dataclass(frozen=True)
class Lexicon:
    rules: tuple[CompiledRule, ...]
    vague: tuple[CompiledRule, ...]
    passive_participles: frozenset[str]
    limits: LexiconLimits

    @property
    def autofix_rules(self) -> tuple[CompiledRule, ...]:
        rules = [rule for rule in self.rules if rule.autofix and rule.replacement is not None]
        return tuple(sorted(rules, key=lambda rule: len(rule.pattern.pattern), reverse=True))


def packaged_lexicon_path() -> Path:
    return Path(__file__).resolve().parent / "data" / "lexicon.yaml"


def load_lexicon(path: str | Path | None = None) -> Lexicon:
    """Load the packaged lexicon, then replace categories present in ``path``."""
    base = _read_yaml(packaged_lexicon_path())
    if path is not None:
        override = _read_yaml(Path(path))
        for key, value in override.items():
            base[key] = value
    try:
        parsed = LexiconFile.model_validate(base)
    except Exception as exc:
        raise DeckcheckError(f"lexicon is invalid: {exc}") from exc
    return _compile(parsed)


def _read_yaml(path: Path) -> dict[str, object]:
    if not path.is_file():
        raise DeckcheckError(f"lexicon not found: {path}")
    payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(payload, dict):
        raise DeckcheckError(f"lexicon {path} must be a mapping")
    return payload


def _compile(parsed: LexiconFile) -> Lexicon:
    rules: list[CompiledRule] = []
    vague: list[CompiledRule] = []
    groups = {
        "llm_isms": parsed.llm_isms,
        "fillers": parsed.fillers,
        "hedges": parsed.hedges,
        "buzzwords": parsed.buzzwords,
        "vague_quantifiers": parsed.vague_quantifiers,
    }
    for category, items in groups.items():
        check_id = _CATEGORY_CHECKS[category]
        for item in items:
            compiled = CompiledRule(
                check_id=item.check_id or check_id,
                pattern=_compile_pattern(item.pattern),
                message=item.message,
                replacement=item.replacement,
                autofix=item.autofix,
                severity="fail" if item.severity == "fail" else "warn",
                source=item.pattern,
            )
            # The file's check_id default is PROSE-LLM. Category wins unless the
            # author set a custom id explicitly. We always stamp the category id
            # when the field is still the default, which keeps YAML short.
            if item.check_id == "PROSE-LLM":
                compiled = CompiledRule(
                    check_id=check_id,
                    pattern=compiled.pattern,
                    message=compiled.message,
                    replacement=compiled.replacement,
                    autofix=compiled.autofix,
                    severity=compiled.severity,
                    source=compiled.source,
                )
            if category == "vague_quantifiers":
                vague.append(compiled)
            else:
                rules.append(compiled)
    participles = frozenset(word.casefold() for word in parsed.passive_participles)
    return Lexicon(rules=tuple(rules), vague=tuple(vague), passive_participles=participles, limits=parsed.limits)


def _compile_pattern(pattern: str) -> re.Pattern[str]:
    try:
        return re.compile(pattern, re.IGNORECASE)
    except re.error as exc:
        raise DeckcheckError(f"bad lexicon pattern '{pattern}': {exc}") from exc
