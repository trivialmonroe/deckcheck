"""Shared result types."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Status = Literal["pass", "warn", "fail"]
Category = Literal["prose", "structure", "layout", "analysis"]


class DeckcheckError(Exception):
    """User-facing error: bad paths, broken formulas, unreadable specs."""


class Finding(BaseModel):
    """One check result. Machine-readable so an agent can read only the failures."""

    model_config = ConfigDict(extra="forbid")

    check_id: str
    status: Status
    message: str
    category: Category
    location: str = ""
    fix: str = ""
    evidence: str = ""


class Report(BaseModel):
    """Aggregated lint and validation report."""

    model_config = ConfigDict(extra="forbid")

    target: str
    status: Status
    prose_score: int = Field(ge=0, le=100)
    prose_band: str
    findings: list[Finding]
    details: dict[str, object] = Field(default_factory=dict)

    @property
    def counts(self) -> dict[str, int]:
        counts = {"pass": 0, "warn": 0, "fail": 0}
        for finding in self.findings:
            counts[finding.status] += 1
        return counts


def overall_status(findings: list[Finding]) -> Status:
    if any(item.status == "fail" for item in findings):
        return "fail"
    if any(item.status == "warn" for item in findings):
        return "warn"
    return "pass"


def prose_band(score: int) -> str:
    if score >= 90:
        return "clean"
    if score >= 75:
        return "light"
    if score >= 60:
        return "mixed"
    if score >= 40:
        return "heavy"
    return "rewrite"


def sort_findings(findings: list[Finding]) -> list[Finding]:
    rank = {"fail": 0, "warn": 1, "pass": 2}
    return sorted(findings, key=lambda item: (rank[item.status], item.check_id, item.location, item.message))
