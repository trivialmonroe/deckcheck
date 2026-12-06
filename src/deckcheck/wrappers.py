"""Third-party prose tools behind Deckcheck's Finding interface.

slop-guard (MIT), proselint (BSD-3-Clause), and textstat (MIT) are imported,
not vendored. If an import fails, the check is reported as unavailable and
the rest of the pipeline still runs.
"""

from __future__ import annotations

from deckcheck.lexicon import LexiconLimits
from deckcheck.models import Finding

_PROSELINT_READY = False


def slop_guard_findings(text: str, location: str) -> tuple[list[Finding], float | None]:
    """Score ``text`` with slop-guard. Returns findings and the numeric score."""
    try:
        from slop_guard import analyze_text
    except Exception as exc:  # pragma: no cover - dependency is installed in CI
        return (
            [
                Finding(
                    check_id="PROSE-SLOP",
                    status="warn",
                    category="prose",
                    location=location,
                    message=f"slop-guard is not importable ({exc}). Install the slop-guard package.",
                )
            ],
            None,
        )
    payload = analyze_text(text)
    score = float(payload.get("score", 0))
    if score < 60:
        status = "fail"
    elif score < 75:
        status = "warn"
    else:
        status = "pass"
    findings = [
        Finding(
            check_id="PROSE-SLOP",
            status=status,
            category="prose",
            location=location,
            message=f"slop-guard score {score:.0f}/100 ({payload.get('band', 'unknown')}).",
            evidence=f"words={payload.get('word_count', 0)}",
        )
    ]
    violations = list(payload.get("violations") or [])
    for violation in violations[:8]:
        match = str(violation.get("match", "")).strip()
        advice = ""
        findings.append(
            Finding(
                check_id="PROSE-SLOP-HIT",
                status="warn" if status != "pass" else "pass",
                category="prose",
                location=location,
                message=f"slop-guard {violation.get('rule', 'rule')}: '{match}'." if match else "slop-guard hit.",
                evidence=str(violation.get("context", ""))[:180],
                fix=advice,
            )
        )
    advice_lines = [str(item) for item in (payload.get("advice") or [])[:3]]
    if advice_lines and findings:
        findings[0].fix = " ".join(advice_lines)
    return findings, score


def proselint_findings(text: str, location: str) -> list[Finding]:
    """Run proselint's packaged checks. Hits are warnings; the tool does not autofix."""
    global _PROSELINT_READY
    try:
        from proselint.checks import __register__
        from proselint.config import DEFAULT, Config, _flatten_checks, _sort_by_specificity
        from proselint.registry import CheckRegistry
        from proselint.tools import LintFile
    except Exception as exc:  # pragma: no cover
        return [
            Finding(
                check_id="PROSE-PROSELINT",
                status="warn",
                category="prose",
                location=location,
                message=f"proselint is not importable ({exc}).",
            )
        ]
    if not _PROSELINT_READY:
        CheckRegistry().register_many(__register__)
        _PROSELINT_READY = True
    config = Config(
        max_errors=int(DEFAULT.get("max_errors", 100)),
        checks=_sort_by_specificity(_flatten_checks(DEFAULT.get("checks", {}))),
    )
    try:
        results = LintFile("<deckcheck>", text).lint(config)
    except Exception as exc:
        return [
            Finding(
                check_id="PROSE-PROSELINT",
                status="warn",
                category="prose",
                location=location,
                message=f"proselint failed on this text ({exc}).",
            )
        ]
    findings: list[Finding] = []
    for result in results[:8]:
        check = result.check_result
        replacement = check.replacements or ""
        findings.append(
            Finding(
                check_id="PROSE-PROSELINT",
                status="warn",
                category="prose",
                location=location,
                message=f"proselint {check.check_path}: {check.message}",
                fix=f"Suggested replacement: {replacement}" if replacement else "",
            )
        )
    if not findings:
        findings.append(
            Finding(
                check_id="PROSE-PROSELINT",
                status="pass",
                category="prose",
                location=location,
                message="proselint found nothing in this text.",
            )
        )
    return findings


def readability_finding(text: str, limits: LexiconLimits, location: str = "deck") -> Finding:
    """Grade the text with textstat. Short text passes without a grade."""
    words = len(text.split())
    if words < limits.min_words_for_readability:
        return Finding(
            check_id="PROSE-READABILITY",
            status="pass",
            category="prose",
            location=location,
            message=f"Only {words} words; skipped the readability grade.",
        )
    try:
        import textstat
    except Exception as exc:  # pragma: no cover
        return Finding(
            check_id="PROSE-READABILITY",
            status="warn",
            category="prose",
            location=location,
            message=f"textstat is not importable ({exc}).",
        )
    grade = float(textstat.flesch_kincaid_grade(text))
    ease = float(textstat.flesch_reading_ease(text))
    if grade > limits.readability_fail_grade:
        status = "fail"
    elif grade > limits.readability_warn_grade:
        status = "warn"
    else:
        status = "pass"
    return Finding(
        check_id="PROSE-READABILITY",
        status=status,
        category="prose",
        location=location,
        message=f"Flesch-Kincaid grade {grade:.1f}, reading ease {ease:.0f}.",
        fix="Split sentences and name the subject if the grade is above 13." if status != "pass" else "",
        evidence=f"words={words}",
    )
