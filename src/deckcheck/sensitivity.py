"""One-way sensitivity, a tornado ranking, break-even, and optional Monte Carlo.

Monte Carlo draws a seeded triangular (or clamped normal) distribution. It is
optional and stays inside the standard library so the run is reproducible.
"""

from __future__ import annotations

import math
import random

from deckcheck.formula import FormulaError, eval_formula
from deckcheck.models import Finding
from deckcheck.spec import AnalysisModel

_MAX_DRAWS = 20000


def run_sensitivity(model: AnalysisModel) -> tuple[list[Finding], dict[str, object]]:
    findings: list[Finding] = []
    details: dict[str, object] = {}
    base = {key: item.value for key, item in model.inputs.items()}
    try:
        base_outcome = eval_formula(model.formula, base)
    except FormulaError as exc:
        return (
            [
                Finding(
                    check_id="MODEL-EVAL",
                    status="fail",
                    category="analysis",
                    location=model.outcome,
                    message=f"Model formula failed: {exc}",
                    fix="Use only input names, arithmetic, and min/max/abs.",
                )
            ],
            details,
        )
    details["base_outcome"] = base_outcome
    findings.append(
        Finding(
            check_id="MODEL-EVAL",
            status="pass",
            category="analysis",
            location=model.outcome,
            message=f"Base {model.outcome} is {_fmt(base_outcome)}.",
            evidence=model.formula,
        )
    )
    rows, range_findings = _one_way(model, base)
    findings.extend(range_findings)
    rows.sort(key=lambda row: float(row["swing"]), reverse=True)
    details["tornado"] = rows
    if rows:
        top = rows[0]
        findings.append(
            Finding(
                check_id="SENS-TORNADO",
                status="pass",
                category="analysis",
                location=str(top["input"]),
                message=(
                    f"Largest swing in {model.outcome} is {top['input']} "
                    f"({_fmt(float(top['swing']))} between low and high)."
                ),
                evidence="; ".join(f"{row['input']}={_fmt(float(row['swing']))}" for row in rows),
            )
        )
    else:
        findings.append(
            Finding(
                check_id="SENS-TORNADO",
                status="warn",
                category="analysis",
                location=model.outcome,
                message="No input has both a low and a high, so there is no tornado.",
                fix="Add low and high on each load-bearing input.",
            )
        )
    findings.extend(_break_even(model, base, base_outcome, details))
    findings.extend(_payback(model, base_outcome, details))
    findings.extend(_monte_carlo(model, details))
    return findings, details


def _one_way(model: AnalysisModel, base: dict[str, float]) -> tuple[list[dict[str, object]], list[Finding]]:
    rows: list[dict[str, object]] = []
    findings: list[Finding] = []
    for key, item in model.inputs.items():
        if item.low is None or item.high is None:
            findings.append(
                Finding(
                    check_id="SENS-RANGE",
                    status="warn",
                    category="analysis",
                    location=key,
                    message=f"Input '{key}' has no low/high range, so it is left out of the tornado.",
                    fix="Set low and high around the base value.",
                )
            )
            continue
        low_values = dict(base)
        high_values = dict(base)
        low_values[key] = item.low
        high_values[key] = item.high
        try:
            low_outcome = eval_formula(model.formula, low_values)
            high_outcome = eval_formula(model.formula, high_values)
        except FormulaError as exc:
            findings.append(
                Finding(
                    check_id="MODEL-EVAL",
                    status="fail",
                    category="analysis",
                    location=key,
                    message=f"Sensitivity failed when moving {key}: {exc}",
                )
            )
            continue
        rows.append(
            {
                "input": key,
                "low": item.low,
                "high": item.high,
                "low_outcome": low_outcome,
                "high_outcome": high_outcome,
                "swing": abs(high_outcome - low_outcome),
            }
        )
    return rows, findings


def _break_even(
    model: AnalysisModel,
    base: dict[str, float],
    base_outcome: float,
    details: dict[str, object],
) -> list[Finding]:
    if not model.solve_for or model.target is None:
        return []
    item = model.inputs[model.solve_for]
    solved = _bisect(model.formula, base, model.solve_for, item, model.target)
    details["break_even"] = {
        "solve_for": model.solve_for,
        "target": model.target,
        "value": solved,
        "base_input": base[model.solve_for],
        "base_outcome": base_outcome,
    }
    if solved is None:
        return [
            Finding(
                check_id="WWHTBT-BREAKEVEN",
                status="warn",
                category="analysis",
                location=model.solve_for,
                message=(
                    f"The {model.outcome} hurdle of {_fmt(model.target)} is not bracketed "
                    f"by the low/high range of {model.solve_for}."
                ),
                fix="Widen the range or pick the input that actually moves the outcome across the hurdle.",
            )
        ]
    if base_outcome + 1e-6 < model.target:
        return [
            Finding(
                check_id="WWHTBT-BASE",
                status="fail",
                category="analysis",
                location=model.solve_for,
                message=(
                    f"Base {model.outcome} is {_fmt(base_outcome)}, below the hurdle {_fmt(model.target)}. "
                    f"Break-even {model.solve_for} is {_fmt(solved)} versus the base {_fmt(base[model.solve_for])}."
                ),
                fix="Do not take the case at the base. Show the break-even on the slide.",
            )
        ]
    return [
        Finding(
            check_id="WWHTBT-BASE",
            status="pass",
            category="analysis",
            location=model.solve_for,
            message=(
                f"Base {model.outcome} clears {_fmt(model.target)}. "
                f"Break-even {model.solve_for} is {_fmt(solved)}."
            ),
        )
    ]


def _bisect(formula: str, base: dict[str, float], key: str, item, target: float) -> float | None:
    low = item.low if item.low is not None else item.value * 0.25
    high = item.high if item.high is not None else item.value * 2 if item.value else item.value + 1
    if low > high:
        low, high = high, low

    def outcome(value: float) -> float:
        values = dict(base)
        values[key] = value
        return eval_formula(formula, values) - target

    try:
        low_gap = outcome(low)
        high_gap = outcome(high)
    except FormulaError:
        return None
    if low_gap == 0:
        return float(low)
    if high_gap == 0:
        return float(high)
    if low_gap * high_gap > 0:
        return None
    for _ in range(60):
        mid = (low + high) / 2
        gap = outcome(mid)
        if low_gap * gap <= 0:
            high = mid
            high_gap = gap
        else:
            low = mid
            low_gap = gap
    return float((low + high) / 2)


def _payback(model: AnalysisModel, base_outcome: float, details: dict[str, object]) -> list[Finding]:
    if model.capex is None:
        return []
    if base_outcome <= 0:
        details["payback_years"] = None
        return [
            Finding(
                check_id="PAYBACK",
                status="fail",
                category="analysis",
                location=model.outcome,
                message=f"Capex is {_fmt(model.capex)} and base {model.outcome} is not positive, so payback is undefined.",
            )
        ]
    years = model.capex / base_outcome
    details["payback_years"] = years
    fail_at = model.payback_fail_years
    warn_at = model.payback_warn_years
    if fail_at is not None and years > fail_at:
        status = "fail"
    elif warn_at is not None and years > warn_at:
        status = "warn"
    else:
        status = "pass"
    return [
        Finding(
            check_id="PAYBACK",
            status=status,
            category="analysis",
            location=model.outcome,
            message=f"Payback at the base case is {years:.2f} years on capex {_fmt(model.capex)}.",
            evidence=f"warn>{warn_at} fail>{fail_at}",
            fix="Lower capex or raise the annual contribution before this goes to the committee."
            if status != "pass"
            else "",
        )
    ]


def _monte_carlo(model: AnalysisModel, details: dict[str, object]) -> list[Finding]:
    draws = max(1, min(int(model.monte_carlo_n), _MAX_DRAWS))
    rng = random.Random(model.seed)
    samples: list[float] = []
    try:
        for _ in range(draws):
            values = {key: _draw(rng, item) for key, item in model.inputs.items()}
            samples.append(eval_formula(model.formula, values))
    except FormulaError as exc:
        return [
            Finding(
                check_id="SENS-MONTECARLO",
                status="fail",
                category="analysis",
                location=model.outcome,
                message=f"Monte Carlo stopped: {exc}",
            )
        ]
    ordered = sorted(samples)
    summary = {
        "n": draws,
        "seed": model.seed,
        "p10": _percentile(ordered, 0.10),
        "p50": _percentile(ordered, 0.50),
        "p90": _percentile(ordered, 0.90),
        "mean": sum(samples) / len(samples),
    }
    status = "pass"
    extra = ""
    if model.success_threshold is not None:
        rate = sum(value >= model.success_threshold for value in samples) / len(samples)
        summary["success_rate"] = rate
        summary["success_threshold"] = model.success_threshold
        extra = f" P(outcome ≥ {_fmt(model.success_threshold)}) = {rate:.0%}."
        if rate < 0.5:
            status = "warn"
    details["monte_carlo"] = summary
    return [
        Finding(
            check_id="SENS-MONTECARLO",
            status=status,
            category="analysis",
            location=model.outcome,
            message=(
                f"Monte Carlo n={draws} seed={model.seed}: "
                f"p10 {_fmt(summary['p10'])}, p50 {_fmt(summary['p50'])}, p90 {_fmt(summary['p90'])}.{extra}"
            ),
            fix="Treat a success rate under half as a reason to shrink the case." if status == "warn" else "",
        )
    ]


def _draw(rng: random.Random, item) -> float:
    low = item.low if item.low is not None else item.value
    high = item.high if item.high is not None else item.value
    mode = min(max(item.value, low), high) if high >= low else item.value
    if math.isclose(low, high):
        return float(low)
    if item.distribution == "normal":
        sigma = (high - low) / 4
        return min(high, max(low, rng.gauss(item.value, sigma)))
    return _triangular(rng, low, mode, high)


def _triangular(rng: random.Random, low: float, mode: float, high: float) -> float:
    span = high - low
    cutoff = (mode - low) / span
    draw = rng.random()
    if draw <= cutoff:
        return low + math.sqrt(draw * span * (mode - low))
    return high - math.sqrt((1 - draw) * span * (high - mode))


def _percentile(ordered: list[float], quantile: float) -> float:
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * quantile
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def _fmt(value: float) -> str:
    absolute = abs(value)
    if absolute >= 1_000_000:
        return f"{value / 1_000_000:.2f} million"
    if absolute >= 1000:
        return f"{value:,.0f}"
    return f"{value:.4g}"
