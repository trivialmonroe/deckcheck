"""Deterministic prose lint and the autofixes that do not need judgment."""

from __future__ import annotations

import re

from deckcheck.lexicon import CompiledRule, Lexicon
from deckcheck.models import Finding
from deckcheck.spec import DeckSpec, cell_plain
from deckcheck.wrappers import proselint_findings, readability_finding, slop_guard_findings

_BE = re.compile(r"\b(?:am|is|are|was|were|be|been|being)\s+([A-Za-z]+)", re.IGNORECASE)
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")
_DIGIT = re.compile(r"\d")
_WORD = re.compile(r"[A-Za-z0-9']+")


def word_count(text: str) -> int:
    return len(_WORD.findall(text))


def lint_prose(spec: DeckSpec, lexicon: Lexicon) -> tuple[list[Finding], float | None]:
    """Lint every narrative field. Returns findings and the deck-level slop score."""
    findings: list[Finding] = []
    fields = _fields(spec)
    for location, text, kind in fields:
        findings.extend(_pattern_findings(text, lexicon.rules, location))
        findings.extend(_vague_findings(text, lexicon.vague, location))
        findings.extend(_passive_findings(text, lexicon.passive_participles, location))
        if kind == "bullet":
            findings.extend(_length_finding(text, location, lexicon, "bullet"))
        elif kind == "title":
            findings.extend(_length_finding(text, location, lexicon, "title"))

    narrative = "\n\n".join(text for _, text, kind in fields if kind in {"title", "bullet", "subtitle", "thought"})
    narrative_slides = {slide.id: slide.narrative for slide in spec.slides}
    per_slide: dict[str, list[str]] = {}
    for location, text, kind in fields:
        if kind not in {"title", "bullet", "subtitle"}:
            continue
        slide_id = location.split()[0]
        per_slide.setdefault(slide_id, []).append(text)

    slop_score: float | None = None
    if word_count(narrative) >= 10:
        deck_findings, slop_score = slop_guard_findings(narrative, "deck")
        findings.extend(deck_findings)
    for slide_id, parts in per_slide.items():
        if not narrative_slides.get(slide_id, True):
            continue
        slide_text = "\n".join(parts)
        if word_count(slide_text) < 10:
            continue
        slide_findings, _score = slop_guard_findings(slide_text, slide_id)
        findings.extend(slide_findings[:1])

    if narrative.strip():
        findings.extend(_proselint_by_slide(spec))
        findings.append(readability_finding(narrative, lexicon.limits, "deck"))
    findings.extend(lint_fragments(spec))
    return findings, slop_score


def _proselint_by_slide(spec: DeckSpec) -> list[Finding]:
    """Run proselint per narrative slide so a repeated word across slides is not one hit."""
    chunks: list[tuple[str, str]] = [("storyline", spec.storyline.governing_thought)]
    for slide in spec.slides:
        if not slide.narrative:
            continue
        parts = [slide.action_title]
        if slide.subtitle:
            parts.append(slide.subtitle)
        parts.extend(bullet.text for bullet in slide.bullets)
        text = "\n".join(parts)
        if word_count(text) >= 8:
            chunks.append((slide.id, text))
    hits: list[Finding] = []
    for location, text in chunks:
        for finding in proselint_findings(text, location):
            if finding.status != "pass":
                hits.append(finding)
    if not hits:
        return [
            Finding(
                check_id="PROSE-PROSELINT",
                status="pass",
                category="prose",
                location="deck",
                message="proselint found nothing in the narrative slides.",
            )
        ]
    return hits[:8]


def prose_penalty_score(findings: list[Finding], slop_score: float | None) -> int:
    """Blend our capped penalties with slop-guard's 0-100 score when it ran."""
    buckets: dict[str, int] = {}
    proselint_hits = 0
    for finding in findings:
        if finding.category != "prose" or finding.status == "pass":
            continue
        if finding.check_id in {"PROSE-SLOP", "PROSE-SLOP-HIT"}:
            continue
        if finding.check_id == "PROSE-PROSELINT":
            proselint_hits += 1
            continue
        weight = 8 if finding.status == "fail" else 3
        buckets[finding.check_id] = buckets.get(finding.check_id, 0) + weight
    penalty = sum(min(value, 20) for value in buckets.values()) + min(12, 2 * proselint_hits)
    internal = max(0, 100 - penalty)
    if slop_score is None:
        return internal
    return int(round(0.6 * internal + 0.4 * slop_score))


def autofix_text(text: str, lexicon: Lexicon) -> tuple[str, list[str]]:
    """Apply deterministic replacements. Returns the new text and a note per change."""
    notes: list[str] = []
    updated = text
    for rule in lexicon.autofix_rules:
        updated, changed = _replace(updated, rule)
        notes.extend(changed)
    updated = re.sub(r"[ \t]{2,}", " ", updated)
    updated = re.sub(r" +([,.;:])", r"\1", updated)
    updated = re.sub(r"\s+\n", "\n", updated).strip()
    if updated:
        updated = updated[0].upper() + updated[1:]
    return updated, notes


def autofix_spec(spec: DeckSpec, lexicon: Lexicon) -> tuple[DeckSpec, list[Finding]]:
    """Return a copy of ``spec`` with deterministic prose replacements applied."""
    updated = spec.model_copy(deep=True)
    findings: list[Finding] = []

    def apply(location: str, text: str) -> str:
        new_text, notes = autofix_text(text, lexicon)
        for note in notes:
            findings.append(
                Finding(
                    check_id="PROSE-AUTOFIX",
                    status="warn",
                    category="prose",
                    location=location,
                    message=note,
                    fix="Applied automatically.",
                )
            )
        return new_text

    updated.storyline.governing_thought = apply("storyline", updated.storyline.governing_thought)
    for slide in updated.slides:
        slide.action_title = apply(f"{slide.id} title", slide.action_title)
        if slide.subtitle:
            slide.subtitle = apply(f"{slide.id} subtitle", slide.subtitle)
        for index, bullet in enumerate(slide.bullets, start=1):
            bullet.text = apply(f"{slide.id} bullet {index}", bullet.text)
        for claim in slide.claims:
            claim.text = apply(f"{slide.id} claim {claim.id}", claim.text)
    return updated, findings


def _fields(spec: DeckSpec) -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = [("storyline", spec.storyline.governing_thought, "thought")]
    for slide in spec.slides:
        rows.append((f"{slide.id} title", slide.action_title, "title"))
        if slide.subtitle:
            rows.append((f"{slide.id} subtitle", slide.subtitle, "subtitle"))
        for index, bullet in enumerate(slide.bullets, start=1):
            rows.append((f"{slide.id} bullet {index}", bullet.text, "bullet"))
        for claim in slide.claims:
            rows.append((f"{slide.id} claim {claim.id}", claim.text, "claim"))
    return rows


def _pattern_findings(text: str, rules: tuple[CompiledRule, ...], location: str) -> list[Finding]:
    findings: list[Finding] = []
    for rule in rules:
        matches = list(rule.pattern.finditer(text))
        for match in matches[:5]:
            fix = ""
            if rule.replacement is not None:
                fix = f"Replace with '{rule.replacement}'." if rule.replacement else "Delete this phrase."
            findings.append(
                Finding(
                    check_id=rule.check_id,
                    status="fail" if rule.severity == "fail" else "warn",
                    category="prose",
                    location=location,
                    message=f"{rule.message} Found '{match.group(0)}'.",
                    fix=fix,
                    evidence=match.group(0),
                )
            )
    return findings


def _vague_findings(text: str, rules: tuple[CompiledRule, ...], location: str) -> list[Finding]:
    findings: list[Finding] = []
    sentences = [part for part in _SENTENCE_SPLIT.split(text.strip()) if part]
    if not sentences:
        sentences = [text]
    for rule in rules:
        for sentence in sentences:
            if not rule.pattern.search(sentence) or _DIGIT.search(sentence):
                continue
            findings.append(
                Finding(
                    check_id=rule.check_id,
                    status="warn",
                    category="prose",
                    location=location,
                    message=rule.message,
                    fix="Put the quantity and the unit in the same sentence.",
                    evidence=sentence[:180],
                )
            )
            break
    return findings


def _passive_findings(text: str, participles: frozenset[str], location: str) -> list[Finding]:
    findings: list[Finding] = []
    seen: set[str] = set()
    for match in _BE.finditer(text):
        word = match.group(1).casefold()
        if word not in participles or word in seen:
            continue
        seen.add(word)
        findings.append(
            Finding(
                check_id="PROSE-PASSIVE",
                status="warn",
                category="prose",
                location=location,
                message=f"Passive construction '{match.group(0)}'. Name the actor.",
                fix="This one is a judgment call; deckcheck does not rewrite it.",
                evidence=match.group(0),
            )
        )
    return findings


def _length_finding(text: str, location: str, lexicon: Lexicon, kind: str) -> list[Finding]:
    count = word_count(text)
    limits = lexicon.limits
    if kind == "bullet":
        hard, soft = limits.max_bullet_words, limits.warn_bullet_words
        label = "Bullet"
    else:
        hard, soft = limits.max_title_words, limits.warn_title_words
        label = "Title"
    if count > hard:
        status = "fail"
    elif count > soft:
        status = "warn"
    else:
        return []
    return [
        Finding(
            check_id="PROSE-LENGTH",
            status=status,
            category="prose",
            location=location,
            message=f"{label} is {count} words (warn over {soft}, fail over {hard}).",
            fix="Cut it to one idea, or move the rest into the appendix.",
        )
    ]


_DANGLING = frozenset(
    {
        "a",
        "an",
        "the",
        "of",
        "to",
        "for",
        "in",
        "on",
        "at",
        "by",
        "with",
        "and",
        "or",
        "but",
        "nor",
        "from",
        "into",
        "over",
        "after",
        "before",
        "within",
        "than",
        "least",
        "as",
        "that",
        "which",
    }
)


def fragment_reason(text: str) -> str | None:
    """Return why ``text`` is a clipped or unfinished sentence, or None.

    Short labels such as ``35%`` or ``Killer`` are left alone. A prose fragment
    fails when it ends on a function word, an ellipsis, or runs on without a stop.
    """
    stripped = " ".join(text.strip().split())
    if not stripped:
        return None
    if stripped.endswith(("...", "…")):
        return "truncated"
    words = _WORD.findall(stripped)
    if len(words) < 4:
        return None
    last = words[-1].casefold()
    if last in _DANGLING:
        return "mid-sentence"
    if len(words) >= 8 and stripped[-1] not in ".!?":
        return "mid-sentence"
    return None


def lint_fragments(spec: DeckSpec) -> list[Finding]:
    """Fail bullets and table cells that were cut off mid-sentence."""
    findings: list[Finding] = []
    for slide in spec.slides:
        for index, bullet in enumerate(slide.bullets, start=1):
            reason = fragment_reason(bullet.text)
            if reason:
                findings.append(_fragment_finding(f"{slide.id} bullet {index}", bullet.text, reason))
        if slide.table is None:
            continue
        for row_index, row in enumerate(slide.table.rows, start=1):
            for column_index, cell in enumerate(row):
                plain = cell_plain(cell)
                if not isinstance(plain, str):
                    continue
                reason = fragment_reason(plain)
                if reason:
                    header = slide.table.columns[column_index] if column_index < len(slide.table.columns) else "cell"
                    findings.append(
                        _fragment_finding(f"{slide.id} {header} row {row_index}", plain, reason)
                    )
    if not findings:
        findings.append(
            Finding(
                check_id="PROSE-FRAGMENT",
                status="pass",
                category="prose",
                location="deck",
                message="No bullet or table cell ends mid-sentence.",
            )
        )
    return findings


def _fragment_finding(location: str, text: str, reason: str) -> Finding:
    if reason == "truncated":
        message = "This text was truncated. Write a complete sentence or split the slide."
    else:
        message = "This text ends mid-sentence. Finish the sentence or move the rest to the next line."
    return Finding(
        check_id="PROSE-FRAGMENT",
        status="fail",
        category="prose",
        location=location,
        message=message,
        fix="Do not clip to a word limit. Use a complete short_label, or wrap onto another slide.",
        evidence=text[:180],
    )


def _replace(text: str, rule: CompiledRule) -> tuple[str, list[str]]:
    notes: list[str] = []

    def _sub(match: re.Match[str]) -> str:
        replacement = rule.replacement or ""
        if replacement:
            replacement = _preserve_case(match.group(0), replacement)
        notes.append(f"Replaced '{match.group(0)}' with '{replacement or '(deleted)'}'.")
        return replacement

    return rule.pattern.sub(_sub, text), notes


def _preserve_case(sample: str, replacement: str) -> str:
    if sample.isupper():
        return replacement.upper()
    if sample[:1].isupper():
        return replacement[:1].upper() + replacement[1:]
    return replacement
