"""So-what check: the ask, the decision, the owner, the date, and the implication.

Heuristics cover a deck that never filled in the decision block. An optional
judge can be passed for borderline slides. It stays off unless the spec sets
decision.llm_judge and the caller supplies a judge.
"""

from __future__ import annotations

import re
from typing import Protocol

from deckcheck.models import Finding
from deckcheck.spec import DeckSpec, SlideSpec

_IMPLICATION = re.compile(
    r"\b(approve|recommend|we should|the ask|next step|therefore|implication|so we)\b",
    re.I,
)
_DATE = re.compile(r"\b20\d{2}-\d{2}-\d{2}\b|\b(?:by|before)\s+(?:month|Q[1-4]|FY\s?\d{2})", re.I)
_OUTCOME = re.compile(
    r"(?:\$?\d[\d,]*(?:\.\d+)?\s*(?:%|percent|million|billion)?).{0,40}\b(?:by|before|in|within|month|year|quarter|FY)\b"
    r"|\b(?:by|before|in|within)\b.{0,40}(?:\$?\d[\d,]*(?:\.\d+)?)",
    re.I,
)
_WEAK_TITLE = re.compile(r"\b(overview|background|landscape|interesting)\b", re.I)
_SKIP_LAYOUTS = frozenset({"title", "section", "premortem"})


class DecisionJudge(Protocol):
    def judge(self, text: str, *, question: str) -> str:
        """Return 'implication' or 'no_implication' for a borderline slide."""


def lint_decision(spec: DeckSpec, judge: DecisionJudge | None = None) -> list[Finding]:
    findings: list[Finding] = []
    text = _deck_text(spec)
    decision = spec.decision
    findings.append(_field("DEC-ASK", "ask", decision.ask, text, r"\b(approve|ask|request)\b", "State the ask in decision.ask."))
    findings.append(
        _field(
            "DEC-NEEDED",
            "decision needed",
            decision.needed,
            text,
            r"\b(decision|go / no-go|go or no-go|no-go)\b",
            "Name the decision this meeting has to make.",
        )
    )
    findings.append(
        _field("DEC-OWNER", "owner", decision.owner, text, r"\b(owner|associate director|decides)\b", "Name the decision owner.")
    )
    findings.append(_deadline(decision.deadline, text))
    findings.extend(_lead(spec))
    findings.extend(_outcomes(spec))
    findings.extend(_implications(spec, judge))
    if decision.llm_judge and judge is None:
        findings.append(
            Finding(
                check_id="DEC-JUDGE",
                status="warn",
                category="analysis",
                location="decision",
                message="llm_judge is on, but no judge was passed. Borderline slides used the heuristic only.",
                fix="Pass a DecisionJudge to build or validate, or turn llm_judge off.",
            )
        )
    return findings


def _field(check_id: str, label: str, value: str, text: str, pattern: str, fix: str) -> Finding:
    if value.strip():
        return Finding(
            check_id=check_id,
            status="pass",
            category="analysis",
            location="decision",
            message=f"The {label} is stated: {value.strip()}",
        )
    if re.search(pattern, text, re.I):
        return Finding(
            check_id=check_id,
            status="warn",
            category="analysis",
            location="decision",
            message=f"The {label} is only implied in the prose. Put it in the decision block.",
            fix=fix,
        )
    return Finding(
        check_id=check_id,
        status="fail",
        category="analysis",
        location="decision",
        message=f"The deck does not state the {label}.",
        fix=fix,
    )


def _deadline(value: str, text: str) -> Finding:
    if value.strip():
        return Finding(
            check_id="DEC-DEADLINE",
            status="pass",
            category="analysis",
            location="decision",
            message=f"The decision date is {value.strip()}.",
        )
    if _DATE.search(text):
        return Finding(
            check_id="DEC-DEADLINE",
            status="warn",
            category="analysis",
            location="decision",
            message="A date appears in the prose, but decision.deadline is empty.",
            fix="Set decision.deadline to the date the owner will decide.",
        )
    return Finding(
        check_id="DEC-DEADLINE",
        status="fail",
        category="analysis",
        location="decision",
        message="The deck does not say when the decision is due.",
        fix="Set decision.deadline.",
    )


def _lead(spec: DeckSpec) -> list[Finding]:
    summary = next((slide for slide in spec.slides if slide.layout == "summary"), None)
    if summary is None:
        return []
    recommendation = spec.decision.recommendation.strip()
    title = summary.action_title.strip()
    if recommendation and _overlap(recommendation, title) >= 0.6:
        return [
            Finding(
                check_id="DEC-LEAD",
                status="pass",
                category="analysis",
                location=summary.id,
                message="The executive summary title is the recommendation.",
            )
        ]
    if _IMPLICATION.search(title) and (_OUTCOME.search(title) or _OUTCOME.search(" ".join(b.text for b in summary.bullets))):
        return [
            Finding(
                check_id="DEC-LEAD",
                status="pass",
                category="analysis",
                location=summary.id,
                message="The executive summary leads with a recommendation and a measurable outcome.",
            )
        ]
    return [
        Finding(
            check_id="DEC-LEAD",
            status="fail",
            category="analysis",
            location=summary.id,
            message="The executive summary does not lead with the recommendation.",
            fix="Open the summary with the decision, the target, and the date.",
            evidence=title,
        )
    ]


def _outcomes(spec: DeckSpec) -> list[Finding]:
    findings: list[Finding] = []
    for slide in spec.slides:
        if slide.layout in _SKIP_LAYOUTS or not slide.narrative:
            continue
        blob = _slide_text(slide)
        recommends = slide.role == "recommendation" or bool(_IMPLICATION.search(blob))
        if not recommends:
            continue
        if _OUTCOME.search(blob):
            findings.append(
                Finding(
                    check_id="DEC-OUTCOME",
                    status="pass",
                    category="analysis",
                    location=slide.id,
                    message="The recommendation names a measurable outcome and a time.",
                )
            )
        else:
            findings.append(
                Finding(
                    check_id="DEC-OUTCOME",
                    status="fail",
                    category="analysis",
                    location=slide.id,
                    message="This recommendation does not name a metric, a target, and a time.",
                    fix="Add the number, the unit, and when it has to be true.",
                    evidence=slide.action_title,
                )
            )
    return findings


def _implications(spec: DeckSpec, judge: DecisionJudge | None) -> list[Finding]:
    findings: list[Finding] = []
    for slide in spec.slides:
        if slide.layout in _SKIP_LAYOUTS or not slide.narrative or slide.role == "premortem":
            continue
        blob = _slide_text(slide)
        if _IMPLICATION.search(blob):
            findings.append(
                Finding(
                    check_id="DEC-IMPLICATION",
                    status="pass",
                    category="analysis",
                    location=slide.id,
                    message="The slide states an implication or a next step.",
                )
            )
            continue
        interesting = slide.role == "interesting" or bool(_WEAK_TITLE.search(slide.action_title))
        if not interesting:
            continue
        if spec.decision.llm_judge and judge is not None and _borderline(blob):
            verdict = judge.judge(blob, question="Does this slide state an implication or a next step?").strip().casefold()
            if verdict == "implication":
                findings.append(
                    Finding(
                        check_id="DEC-IMPLICATION",
                        status="pass",
                        category="analysis",
                        location=slide.id,
                        message="The judge reads an implication on this borderline slide.",
                    )
                )
                continue
            if verdict == "no_implication":
                findings.append(
                    Finding(
                        check_id="DEC-IMPLICATION",
                        status="fail",
                        category="analysis",
                        location=slide.id,
                        message="The judge reads this as interesting, with no implication.",
                        fix="Add the so-what: what changes, by how much, and by when.",
                    )
                )
                continue
        findings.append(
            Finding(
                check_id="DEC-IMPLICATION",
                status="fail",
                category="analysis",
                location=slide.id,
                message="Interesting, but the slide does not say what to do about it.",
                fix="Add a recommendation, an implication, or a next step.",
                evidence=slide.action_title,
            )
        )
    return findings


def _borderline(text: str) -> bool:
    return bool(re.search(r"\b(maybe|might|could|watch|monitor)\b", text, re.I))


def _deck_text(spec: DeckSpec) -> str:
    parts = [spec.storyline.governing_thought, spec.decision.ask, spec.decision.needed, spec.decision.recommendation]
    parts.extend(_slide_text(slide) for slide in spec.slides)
    return "\n".join(parts)


def _slide_text(slide: SlideSpec) -> str:
    parts = [slide.action_title, slide.subtitle or ""]
    parts.extend(bullet.text for bullet in slide.bullets)
    return "\n".join(parts)


def _overlap(left: str, right: str) -> float:
    a = set(re.findall(r"[a-z0-9]+", left.casefold()))
    b = set(re.findall(r"[a-z0-9]+", right.casefold()))
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)
