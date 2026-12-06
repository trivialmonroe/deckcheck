"""Chart type, title consistency, sort, axis zero, labels, and highlight.

The recommender is deterministic: a bridge for a change, a sorted bar for a
ranking, a line for a trend, a bar for a part-to-whole. Pie charts past four
slices fail. Highlighting is applied by the renderer from the same rules.
"""

from __future__ import annotations

import re

from deckcheck.models import Finding
from deckcheck.spec import ChartSpec, DeckSpec
from deckcheck.structure import quantities

_TIME = re.compile(r"^(?:FY\s?\d{2,4}|Q[1-4](?:\s?\d{2,4})?|20\d{2}|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)", re.I)
_RANK = re.compile(r"\b(rank|ranked|ranking|largest|highest|smallest|lowest|top)\b", re.I)
_BRIDGE = re.compile(r"\b(bridge|waterfall|change|delta|walk)\b", re.I)
_TREND = re.compile(r"\b(trend|over time|trajectory|grew|growth)\b", re.I)
_ABOVE = re.compile(r"\b(above|higher than|more than|over)\b", re.I)
_BELOW = re.compile(r"\b(below|lower than|less than|under)\b", re.I)
_NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
_MUTED = "C5CDD1"
_HIGHLIGHT = "0B1F33"


def lint_charts(spec: DeckSpec) -> list[Finding]:
    findings: list[Finding] = []
    for slide in spec.slides:
        if slide.chart is None:
            continue
        findings.extend(_type_check(slide.id, slide.action_title, slide.chart))
        findings.extend(_consistency(slide.id, slide.action_title, slide.chart))
        findings.extend(_sort_check(slide.id, slide.action_title, slide.chart))
        findings.extend(_axis(slide.id, slide.chart))
        findings.extend(_labels(slide.id, slide.chart))
    return findings


def highlight_indexes(chart: ChartSpec, title: str) -> set[int]:
    """Indexes in the first series that the action title is about. Empty means color all."""
    if not chart.highlight or not chart.series:
        return set()
    if chart.kind not in {"column", "bar", "pie"}:
        return set()
    numbers = _title_numbers(title)
    if not numbers:
        return set()
    target = numbers[0]
    return {index for index, value in enumerate(chart.series[0].values) if _close(value, target)}


def highlight_color(index: int, hits: set[int], fallback: str) -> str:
    if not hits:
        return fallback
    return _HIGHLIGHT if index in hits else _MUTED


def _type_check(slide_id: str, title: str, chart: ChartSpec) -> list[Finding]:
    recommended = recommend_chart(chart, title)
    slices = len(chart.categories)
    if chart.kind == "pie" and slices > 4:
        return [
            Finding(
                check_id="CHART-TYPE",
                status="fail",
                category="analysis",
                location=slide_id,
                message=f"A pie with {slices} slices hides the comparison. Use a bar.",
                fix="Switch kind to bar. Pie is a poor fit past four slices.",
            )
        ]
    if recommended != chart.kind:
        return [
            Finding(
                check_id="CHART-TYPE",
                status="warn",
                category="analysis",
                location=slide_id,
                message=f"This {chart.kind} chart reads more clearly as a {recommended}.",
                fix=f"Change kind to {recommended}, or rewrite the title so it matches the chart.",
            )
        ]
    return [
        Finding(
            check_id="CHART-TYPE",
            status="pass",
            category="analysis",
            location=slide_id,
            message=f"The {chart.kind} chart matches the shape of the data.",
        )
    ]


def recommend_chart(chart: ChartSpec, title: str) -> str:
    values = list(chart.series[0].values) if chart.series else []
    if _part_to_whole(values, chart.unit):
        return "bar"
    if _BRIDGE.search(title) or (any(value < 0 for value in values) and _BRIDGE.search(title + " " + " ".join(chart.categories))):
        return "waterfall"
    if _looks_like_time(chart.categories) and (_TREND.search(title) or chart.kind == "line"):
        return "line"
    if _RANK.search(title):
        return "bar"
    if chart.kind == "pie":
        return "bar"
    return chart.kind


def _consistency(slide_id: str, title: str, chart: ChartSpec) -> list[Finding]:
    if not chart.series:
        return []
    values = [float(value) for value in chart.series[0].values]
    numbers = _title_numbers(title)
    missing = [number for number in numbers if not any(_close(number, value) for value in values)]
    problems: list[str] = []
    if missing:
        problems.append("title number " + ", ".join(f"{number:g}" for number in missing) + " is not in the chart")
    if len(numbers) >= 2 and _ABOVE.search(title) and not numbers[0] > numbers[1]:
        problems.append(f"{numbers[0]:g} is not above {numbers[1]:g}")
    if len(numbers) >= 2 and _BELOW.search(title) and not numbers[0] < numbers[1]:
        problems.append(f"{numbers[0]:g} is not below {numbers[1]:g}")
    named = _named_comparison(title, chart.categories, values)
    if named:
        problems.append(named)
    if problems:
        return [
            Finding(
                check_id="CHART-CONSISTENCY",
                status="fail",
                category="analysis",
                location=slide_id,
                message="Title and chart disagree: " + "; ".join(problems) + ".",
                fix="Change the title or the data so the sentence is true of the picture.",
                evidence=title,
            )
        ]
    if not numbers and named is None:
        return [
            Finding(
                check_id="CHART-CONSISTENCY",
                status="pass",
                category="analysis",
                location=slide_id,
                message="The title makes no numeric claim the chart can contradict.",
            )
        ]
    return [
        Finding(
            check_id="CHART-CONSISTENCY",
            status="pass",
            category="analysis",
            location=slide_id,
            message="The numbers and direction words in the title agree with the chart.",
        )
    ]


def _sort_check(slide_id: str, title: str, chart: ChartSpec) -> list[Finding]:
    if chart.kind not in {"bar", "column"} or not _RANK.search(title) or not chart.series:
        return [
            Finding(
                check_id="CHART-SORT",
                status="pass",
                category="analysis",
                location=slide_id,
                message="This chart does not claim a ranking.",
            )
        ]
    values = list(chart.series[0].values)
    if values == sorted(values, reverse=True):
        return [
            Finding(
                check_id="CHART-SORT",
                status="pass",
                category="analysis",
                location=slide_id,
                message="The ranking is sorted from largest to smallest.",
            )
        ]
    return [
        Finding(
            check_id="CHART-SORT",
            status="fail",
            category="analysis",
            location=slide_id,
            message="The title claims a ranking, but the bars are not sorted.",
            fix="Sort categories by value, largest first.",
            evidence=", ".join(f"{value:g}" for value in values),
        )
    ]


def _axis(slide_id: str, chart: ChartSpec) -> list[Finding]:
    if chart.kind not in {"bar", "column"}:
        return []
    if chart.axis_min is None or chart.axis_min == 0:
        return [
            Finding(
                check_id="CHART-AXIS",
                status="pass",
                category="analysis",
                location=slide_id,
                message="The bar axis starts at zero.",
            )
        ]
    return [
        Finding(
            check_id="CHART-AXIS",
            status="fail",
            category="analysis",
            location=slide_id,
            message=f"The bar axis starts at {chart.axis_min:g}, which exaggerates the gap.",
            fix="Remove axis_min so the axis starts at zero.",
        )
    ]


def _labels(slide_id: str, chart: ChartSpec) -> list[Finding]:
    problems: list[str] = []
    if not chart.unit.strip():
        problems.append("no unit")
    if any(not category.strip() for category in chart.categories):
        problems.append("a blank category")
    if any(not series.name.strip() for series in chart.series):
        problems.append("a blank series name")
    if problems:
        return [
            Finding(
                check_id="CHART-LABEL",
                status="fail",
                category="analysis",
                location=slide_id,
                message="Chart is missing " + " and ".join(problems) + ".",
                fix="Name every series and category, and set the unit.",
            )
        ]
    return [
        Finding(
            check_id="CHART-LABEL",
            status="pass",
            category="analysis",
            location=slide_id,
            message=f"Categories, series, and unit ({chart.unit}) are labeled.",
        )
    ]


def _part_to_whole(values: list[float], unit: str) -> bool:
    if not values or any(value < 0 for value in values):
        return False
    total = sum(values)
    if "percent" in unit.casefold() or unit.strip() == "%":
        return 95 <= total <= 105
    return False


def _looks_like_time(categories: list[str]) -> bool:
    hits = sum(1 for category in categories if _TIME.search(category.strip()))
    return hits >= max(2, len(categories) - 1)


def _title_numbers(title: str) -> list[float]:
    numbers: list[float] = []
    for token in quantities(title):
        match = _NUMBER.search(token)
        if not match:
            continue
        value = float(match.group(0).replace(",", ""))
        if re.search(r"million", token, re.I):
            value *= 1_000_000
        numbers.append(value)
    return numbers


def _named_comparison(title: str, categories: list[str], values: list[float]) -> str | None:
    lowered = title.casefold()
    present = [(category, values[index]) for index, category in enumerate(categories) if category.casefold() in lowered]
    if len(present) < 2:
        return None
    if not (_ABOVE.search(title) or _BELOW.search(title)):
        return None
    first = min(present, key=lambda item: lowered.find(item[0].casefold()))
    second = max(present, key=lambda item: lowered.find(item[0].casefold()))
    if first[0] == second[0]:
        return None
    if _ABOVE.search(title) and not first[1] > second[1]:
        return f"{first[0]} ({first[1]:g}) is not above {second[0]} ({second[1]:g})"
    if _BELOW.search(title) and not first[1] < second[1]:
        return f"{first[0]} ({first[1]:g}) is not below {second[0]} ({second[1]:g})"
    return None


def _close(left: float, right: float) -> bool:
    return abs(left - right) <= max(0.51, abs(right) * 0.02)
