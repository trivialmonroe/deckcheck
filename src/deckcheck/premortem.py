"""Pre-mortem from the WWHTBT ledger.

Conditions are ranked by low confidence times load: killer flags and tornado
swing raise the score. The top three become an appendix slide. A high-risk
condition that is still not cited anywhere in the deck fails validation.
"""

from __future__ import annotations

from deckcheck.models import Finding
from deckcheck.sensitivity import run_sensitivity
from deckcheck.spec import Claim, DeckSpec, SlideSpec, TableSpec


def rank_conditions(spec: DeckSpec, tornado: list[dict[str, object]] | None = None) -> list[dict[str, object]]:
    swings = _swings(tornado or [])
    total = sum(swings.values()) or 1.0
    ranked: list[dict[str, object]] = []
    for condition in spec.ledger:
        share = swings.get(condition.input_key or "", 0.0) / total
        weight = 1.0
        if condition.load_bearing:
            weight += 1.0
        if condition.killer:
            weight += 2.0
        score = (1.0 - condition.confidence) * weight * (1.0 + share)
        ranked.append(
            {
                "id": condition.id,
                "statement": condition.statement,
                "short_label": condition.short_label.strip(),
                "confidence": condition.confidence,
                "killer": condition.killer,
                "load_bearing": condition.load_bearing,
                "score": round(score, 4),
                "gap": _gap(condition.confidence, condition.killer),
                "test": condition.test.strip() or "Name the observation that would confirm or kill this.",
                "evidence_tag": condition.evidence_tag,
            }
        )
    ranked.sort(key=lambda item: float(item["score"]), reverse=True)
    return ranked


def attach_premortem(spec: DeckSpec) -> tuple[DeckSpec, dict[str, object]]:
    """Return a spec that contains a pre-mortem slide when auto is on, plus the ranking."""
    tornado: list[dict[str, object]] = []
    if spec.model is not None:
        _findings, details = run_sensitivity(spec.model)
        raw = details.get("tornado") or []
        if isinstance(raw, list):
            tornado = [row for row in raw if isinstance(row, dict)]
    ranked = rank_conditions(spec, tornado)
    details_out: dict[str, object] = {"premortem": ranked[: spec.premortem.limit], "premortem_ranking": ranked}
    if not spec.premortem.auto or not ranked:
        return spec, details_out
    if any(slide.layout == "premortem" or slide.role == "premortem" for slide in spec.slides):
        return spec, details_out
    section = "appendix" if any(item.id == "appendix" for item in spec.storyline.sections) else spec.storyline.sections[-1].id
    chosen = ranked[: max(spec.premortem.limit, 1)]
    updated = spec.model_copy(deep=True)
    slides = list(updated.slides)
    insert_at = next((index for index, item in enumerate(slides) if item.id == "s-methods"), len(slides))
    for offset, chunk in enumerate(_chunks(chosen)):
        slides.insert(insert_at + offset, _premortem_slide(chunk, section, offset, len(_chunks(chosen))))
    updated.slides = slides
    details_out["premortem_added"] = True
    return updated, details_out


def lint_premortem(spec: DeckSpec, ranked: list[dict[str, object]]) -> list[Finding]:
    if not ranked:
        return [
            Finding(
                check_id="PREMORTEM-RANK",
                status="pass",
                category="analysis",
                location="ledger",
                message="No WWHTBT conditions to rank.",
            )
        ]
    cited = {ledger_id for slide in spec.slides for claim in slide.claims for ledger_id in claim.ledger_ids}
    limit = spec.premortem.limit
    top_ids = {str(item["id"]) for item in ranked[:limit]}
    high_risk = []
    for item in ranked:
        if item["killer"] or str(item["id"]) in top_ids:
            high_risk.append(item)
    findings = [
        Finding(
            check_id="PREMORTEM-RANK",
            status="pass",
            category="analysis",
            location="ledger",
            message="Top risks: " + "; ".join(f"{item['id']} ({item['score']})" for item in ranked[:limit]),
            evidence="; ".join(str(item["gap"]) for item in ranked[:limit]),
        )
    ]
    has_slide = any(slide.layout == "premortem" or slide.role == "premortem" for slide in spec.slides)
    findings.append(
        Finding(
            check_id="PREMORTEM-SLIDE",
            status="pass" if has_slide else "fail",
            category="analysis",
            location="s-premortem" if has_slide else "deck",
            message="A pre-mortem slide is in the deck." if has_slide else "No pre-mortem slide addresses the top risks.",
            fix="" if has_slide else "Leave premortem.auto on, or add a slide with role premortem.",
        )
    )
    for item in high_risk:
        if str(item["id"]) in cited:
            findings.append(
                Finding(
                    check_id="PREMORTEM-GAP",
                    status="pass",
                    category="analysis",
                    location=str(item["id"]),
                    message=f"High-risk condition '{item['id']}' is addressed in the deck.",
                )
            )
        else:
            findings.append(
                Finding(
                    check_id="PREMORTEM-GAP",
                    status="fail",
                    category="analysis",
                    location=str(item["id"]),
                    message=(
                        f"High-risk condition is not addressed: {item['statement']} "
                        f"Gap: {item['gap']}. Test: {item['test']}"
                    ),
                    fix="Cite this condition on a slide, or put it on the pre-mortem with the test that would resolve it.",
                )
            )
    return findings


def _chunks(items: list[dict[str, object]]) -> list[list[dict[str, object]]]:
    """Split the ranking across slides so each cell can wrap. Never clip a sentence."""
    if not items:
        return []
    long = any(_words(str(item.get("short_label") or item["statement"])) > 28 or _words(str(item["test"])) > 28 for item in items)
    size = 1 if long else 2 if len(items) > 3 else len(items)
    return [items[index : index + size] for index in range(0, len(items), size)]


def _premortem_slide(chunk: list[dict[str, object]], section: str, offset: int, pages: int) -> SlideSpec:
    slide_id = "s-premortem" if offset == 0 else f"s-premortem-{offset + 1}"
    if pages == 1:
        title = "These are the ways this case is wrong, and the test that would settle each."
    else:
        title = f"Ways this case is wrong, page {offset + 1} of {pages}."
    rows = [
        [
            _risk_text(item),
            f"{float(item['confidence']):.0%}",
            _impact(item),
            _finish(str(item["test"])),
        ]
        for item in chunk
    ]
    claims = [
        Claim(
            id=f"pm-{item['id']}",
            text=str(item["statement"]),
            evidence_tags=[str(item["evidence_tag"])] if item["evidence_tag"] else [],
            ledger_ids=[str(item["id"])],
        )
        for item in chunk
        if item["evidence_tag"]
    ]
    return SlideSpec(
        id=slide_id,
        layout="premortem",
        section=section,
        role="premortem",
        action_title=title,
        table=TableSpec(
            columns=["Risk", "Confidence", "Impact", "Test"],
            rows=rows,
        ),
        sources=["WWHTBT ledger in this spec"],
        claims=claims,
        narrative=True,
    )


def _risk_text(item: dict[str, object]) -> str:
    label = str(item.get("short_label") or "").strip()
    source = label or str(item["statement"]).strip()
    return _finish(source)


def _finish(text: str) -> str:
    """Keep the full sentence. Add a stop only when the author omitted one."""
    cleaned = " ".join(text.split())
    if not cleaned:
        return cleaned
    if cleaned[-1] in ".!?":
        return cleaned
    return cleaned + "."


def _impact(item: dict[str, object]) -> str:
    parts: list[str] = []
    if item.get("killer"):
        parts.append("Killer")
    if item.get("load_bearing"):
        parts.append("Load-bearing")
    if float(item.get("score") or 0) >= 1:
        parts.append("High swing")
    return ", ".join(parts) or "Watch"


def _words(text: str) -> int:
    return len(text.split())


def _swings(tornado: list[dict[str, object]]) -> dict[str, float]:
    swings: dict[str, float] = {}
    for row in tornado:
        key = str(row.get("input", ""))
        try:
            swings[key] = float(row.get("swing", 0.0))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            swings[key] = 0.0
    return swings


def _gap(confidence: float, killer: bool) -> str:
    if confidence < 0.5:
        return f"confidence is only {confidence:.2f}, and nothing has confirmed it yet"
    if killer:
        return "this is a killer assumption and no slide accepts or rejects it"
    return "the deck never says what evidence would change the call"
