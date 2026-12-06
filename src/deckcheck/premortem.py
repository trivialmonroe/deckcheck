"""Pre-mortem from the WWHTBT ledger.

Conditions are ranked by low confidence times load: killer flags and tornado
swing raise the score. The top three become an appendix slide. A high-risk
condition that is still not cited anywhere in the deck fails validation.
"""

from __future__ import annotations

from deckcheck.models import Finding
from deckcheck.sensitivity import run_sensitivity
from deckcheck.spec import Claim, DeckSpec, SlideSpec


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
    bullets = [_short_bullet(item) for item in chosen]
    claims = [
        Claim(
            id=f"pm-{item['id']}",
            text=str(item["statement"]),
            evidence_tags=[str(item["evidence_tag"])] if item["evidence_tag"] else [],
            ledger_ids=[str(item["id"])],
        )
        for item in chosen
        if item["evidence_tag"]
    ]
    slide = SlideSpec(
        id="s-premortem",
        layout="premortem",
        section=section,
        role="premortem",
        action_title="Three ways this case is wrong, and the test that would settle each.",
        bullets=[{"text": text} for text in bullets],
        sources=["WWHTBT ledger in this spec"],
        claims=claims,
        narrative=True,
    )
    updated = spec.model_copy(deep=True)
    slides = list(updated.slides)
    insert_at = next((index for index, item in enumerate(slides) if item.id == "s-methods"), len(slides))
    slides.insert(insert_at, slide)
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


def _short_bullet(item: dict[str, object]) -> str:
    statement = " ".join(str(item["statement"]).split()[:6]).rstrip(".")
    test = " ".join(str(item["test"]).split()[:6]).rstrip(".")
    confidence = float(item["confidence"])
    return f"{statement}. Gap: confidence {confidence:.0%}. Test: {test}."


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
