"""Markdown and JSON reports.

JSON omits passing rows unless ``full`` is set, so an agent can read the
failures without paying for the passes. The pass count is always present.
"""

from __future__ import annotations

import json
from pathlib import Path

from deckcheck.models import Finding, Report, overall_status, prose_band, sort_findings
from deckcheck.version import __version__


def make_report(
    target: str,
    findings: list[Finding],
    *,
    prose_score: int,
    details: dict[str, object] | None = None,
) -> Report:
    ordered = sort_findings(findings)
    score = max(0, min(100, int(prose_score)))
    return Report(
        target=target,
        status=overall_status(ordered),
        prose_score=score,
        prose_band=prose_band(score),
        findings=ordered,
        details=details or {},
    )


def to_json(report: Report, *, full: bool = False) -> dict[str, object]:
    payload: dict[str, object] = {
        "tool": "deckcheck",
        "version": __version__,
        "target": report.target,
        "status": report.status,
        "prose_score": report.prose_score,
        "prose_band": report.prose_band,
        "counts": report.counts,
        "failures": [_row(item) for item in report.findings if item.status == "fail"],
        "warnings": [_row(item) for item in report.findings if item.status == "warn"],
        "details": report.details,
    }
    if full:
        payload["passes"] = [_row(item) for item in report.findings if item.status == "pass"]
    return payload


def write_json(report: Report, path: str | Path, *, full: bool = False) -> None:
    Path(path).write_text(json.dumps(to_json(report, full=full), indent=2) + "\n", encoding="utf-8")


def to_markdown(report: Report) -> str:
    counts = report.counts
    lines = [
        f"# Deckcheck report — {report.target}",
        "",
        f"Status: **{report.status.upper()}**",
        f"Prose score: **{report.prose_score}/100** ({report.prose_band})",
        "",
        "## Summary",
        "",
        "| Status | Count |",
        "| --- | ---: |",
        f"| pass | {counts['pass']} |",
        f"| warn | {counts['warn']} |",
        f"| fail | {counts['fail']} |",
        "",
    ]
    for status, heading in (("fail", "Failures"), ("warn", "Warnings"), ("pass", "Passes")):
        rows = [item for item in report.findings if item.status == status]
        lines.append(f"## {heading}")
        lines.append("")
        if not rows:
            lines.append("None.")
            lines.append("")
            continue
        for item in rows:
            where = f" `{item.location}`" if item.location else ""
            lines.append(f"### {item.check_id}{where}")
            lines.append("")
            lines.append(item.message)
            if item.evidence:
                lines.append("")
                lines.append(f"Evidence: {item.evidence}")
            if item.fix:
                lines.append("")
                lines.append(f"Fix: {item.fix}")
            lines.append("")
    if report.details:
        lines.append("## Analysis detail")
        lines.append("")
        lines.append("```json")
        lines.append(json.dumps(report.details, indent=2, default=str))
        lines.append("```")
        lines.append("")
    return "\n".join(lines)


def write_markdown(report: Report, path: str | Path) -> None:
    Path(path).write_text(to_markdown(report), encoding="utf-8")


def summary_text(report: Report, *, full: bool = False) -> str:
    counts = report.counts
    lines = [
        f"{report.status.upper()}  prose {report.prose_score}/100 ({report.prose_band})",
        f"pass {counts['pass']}  warn {counts['warn']}  fail {counts['fail']}",
    ]
    visible = report.findings if full else [item for item in report.findings if item.status != "pass"]
    for item in visible:
        where = f"  {item.location}" if item.location else ""
        lines.append(f"{item.status.upper():4}  {item.check_id}{where}  {item.message}")
    return "\n".join(lines)


def _row(item: Finding) -> dict[str, str]:
    row = {
        "check_id": item.check_id,
        "status": item.status,
        "category": item.category,
        "location": item.location,
        "message": item.message,
    }
    if item.fix:
        row["fix"] = item.fix
    if item.evidence:
        row["evidence"] = item.evidence
    return row
