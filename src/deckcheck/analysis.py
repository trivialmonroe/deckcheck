"""Analysis validation: benchmarks, priors, bridges, coverage, sensitivity, tables.

Uncited constants fail the run. The evidence-tag rule is the same idea as
capex-atlas (Apache-2.0): a number without a citation is not a result.
No code is copied from that project.
"""

from __future__ import annotations

from datetime import date

from deckcheck.charts import lint_charts
from deckcheck.decision import DecisionJudge, lint_decision
from deckcheck.models import DeckcheckError, Finding
from deckcheck.premortem import lint_premortem, rank_conditions
from deckcheck.sensitivity import run_sensitivity
from deckcheck.sources import lint_sources
from deckcheck.spec import DeckSpec, LoadedDeck, Metric, load_spec
from deckcheck.store import Benchmark, BenchmarkStore
from deckcheck.structure import slide_quantities
from deckcheck.tables import lint_tables
from deckcheck.units import UnitError, convert


def validate_loaded(
    loaded: LoadedDeck,
    store: BenchmarkStore | None = None,
    *,
    judge: DecisionJudge | None = None,
    premortem_ranked: list[dict[str, object]] | None = None,
) -> tuple[list[Finding], dict[str, object]]:
    """Run every analysis check. Benchmarks and priors are loaded into ``store``."""
    spec = loaded.spec
    database = store or BenchmarkStore()
    findings: list[Finding] = []
    if spec.benchmarks_file:
        path = loaded.resolve(spec.benchmarks_file)
        if not path.is_file():
            raise DeckcheckError(f"benchmarks file not found: {path}")
        database.import_yaml(path)
    for prior in spec.prior_specs:
        path = loaded.resolve(prior.path)
        if not path.is_file():
            findings.append(
                Finding(
                    check_id="PRIOR-FILE",
                    status="fail",
                    category="analysis",
                    location=prior.label,
                    message=f"Prior spec not found: {prior.path}",
                )
            )
            continue
        database.ingest_spec(load_spec(path).spec, prior.label)
    findings.extend(_coverage(spec))
    findings.extend(_benchmarks(spec, database))
    findings.extend(_priors(spec, database))
    findings.extend(_bridges(spec))
    findings.extend(_percents(spec))
    findings.extend(_model_links(spec))
    details: dict[str, object] = {}
    if spec.model is None:
        findings.append(
            Finding(
                check_id="MODEL-EVAL",
                status="warn",
                category="analysis",
                location="model",
                message="This spec has no calculation model, so break-even and sensitivity were skipped.",
                fix="Add a model.formula over the load-bearing inputs.",
            )
        )
    else:
        model_findings, details = run_sensitivity(spec.model)
        findings.extend(model_findings)
    findings.extend(lint_tables(loaded))
    findings.extend(lint_sources(loaded))
    findings.extend(lint_decision(spec, judge))
    findings.extend(lint_charts(spec))
    ranked = premortem_ranked if premortem_ranked is not None else rank_conditions(spec, _tornado(details))
    findings.extend(lint_premortem(spec, ranked))
    if ranked:
        details["premortem"] = ranked[: spec.premortem.limit]
        details["premortem_ranking"] = ranked
    return findings, details


def _tornado(details: dict[str, object]) -> list[dict[str, object]]:
    raw = details.get("tornado") or []
    if isinstance(raw, list):
        return [row for row in raw if isinstance(row, dict)]
    return []


def _coverage(spec: DeckSpec) -> list[Finding]:
    findings: list[Finding] = []
    catalog = {item.tag: item for item in spec.evidence}
    findings.extend(_uncited(spec, catalog))
    ledger_ids = {item.id for item in spec.ledger}
    referenced: set[str] = set()
    for slide in spec.slides:
        for claim in slide.claims:
            referenced.update(claim.ledger_ids)
            problems: list[str] = []
            if not claim.evidence_tags:
                problems.append("no evidence tag")
            else:
                unknown = [tag for tag in claim.evidence_tags if tag not in catalog]
                if unknown:
                    problems.append("unknown evidence tags " + ", ".join(unknown))
            if not claim.ledger_ids:
                problems.append("no ledger condition")
            else:
                missing = [item for item in claim.ledger_ids if item not in ledger_ids]
                if missing:
                    problems.append("unknown ledger ids " + ", ".join(missing))
            if problems:
                findings.append(
                    Finding(
                        check_id="CLAIM-COVERAGE",
                        status="fail",
                        category="analysis",
                        location=f"{slide.id} {claim.id}",
                        message=f"Claim '{claim.text}' has {' and '.join(problems)}.",
                        fix="Attach an evidence tag from the catalog and a WWHTBT condition.",
                    )
                )
            else:
                findings.append(
                    Finding(
                        check_id="CLAIM-COVERAGE",
                        status="pass",
                        category="analysis",
                        location=f"{slide.id} {claim.id}",
                        message="Claim is tied to evidence and a ledger condition.",
                    )
                )
        quantified = bool(slide_quantities(slide))
        if quantified and slide.narrative and slide.layout not in {"title", "section"} and not slide.claims:
            findings.append(
                Finding(
                    check_id="SLIDE-CLAIM",
                    status="fail",
                    category="analysis",
                    location=slide.id,
                    message="This slide states a quantity but has no claim in the ledger.",
                    fix="Add a claim that points at the evidence tag and the WWHTBT condition.",
                )
            )
        elif quantified and slide.narrative and slide.layout not in {"title", "section"} and slide.claims:
            findings.append(
                Finding(
                    check_id="SLIDE-CLAIM",
                    status="pass",
                    category="analysis",
                    location=slide.id,
                    message="Quantified slide has at least one claim.",
                )
            )
    for condition in spec.ledger:
        if condition.evidence_tag and condition.evidence_tag not in catalog:
            findings.append(
                Finding(
                    check_id="EVIDENCE-UNKNOWN",
                    status="fail",
                    category="analysis",
                    location=condition.id,
                    message=f"Ledger condition cites unknown evidence tag '{condition.evidence_tag}'.",
                )
            )
        if condition.load_bearing and condition.id not in referenced:
            findings.append(
                Finding(
                    check_id="LEDGER-ORPHAN",
                    status="fail",
                    category="analysis",
                    location=condition.id,
                    message=f"Load-bearing condition is not cited by any slide: {condition.statement}",
                    fix="Put the condition on the slide that depends on it, or drop it from the ledger.",
                )
            )
        elif condition.load_bearing:
            findings.append(
                Finding(
                    check_id="LEDGER-ORPHAN",
                    status="pass",
                    category="analysis",
                    location=condition.id,
                    message="Load-bearing condition is cited by a slide.",
                )
            )
        if condition.load_bearing and not condition.test.strip():
            findings.append(
                Finding(
                    check_id="WWHTBT-TEST",
                    status="fail",
                    category="analysis",
                    location=condition.id,
                    message="Load-bearing condition has no test.",
                    fix="Write the observation that would confirm or kill it.",
                )
            )
        elif condition.load_bearing:
            findings.append(
                Finding(
                    check_id="WWHTBT-TEST",
                    status="pass",
                    category="analysis",
                    location=condition.id,
                    message="Load-bearing condition has a test.",
                )
            )
        if condition.killer and condition.confidence < 0.5:
            findings.append(
                Finding(
                    check_id="WWHTBT-KILLER",
                    status="fail",
                    category="analysis",
                    location=condition.id,
                    message=(
                        f"Killer condition confidence is {condition.confidence:.2f}. "
                        "Below 0.5 the case should not go forward on this belief."
                    ),
                    evidence=condition.statement,
                    fix=condition.test or "Design a test before the decision meeting.",
                )
            )
        elif condition.killer and condition.confidence < 0.7:
            findings.append(
                Finding(
                    check_id="WWHTBT-KILLER",
                    status="warn",
                    category="analysis",
                    location=condition.id,
                    message=f"Killer condition confidence is {condition.confidence:.2f}. Say so on the slide.",
                    evidence=condition.statement,
                )
            )
        elif condition.killer:
            findings.append(
                Finding(
                    check_id="WWHTBT-KILLER",
                    status="pass",
                    category="analysis",
                    location=condition.id,
                    message=f"Killer condition confidence is {condition.confidence:.2f}.",
                )
            )
    return findings


def _uncited(spec: DeckSpec, catalog: dict) -> list[Finding]:
    findings: list[Finding] = []
    problems = 0
    for item in [*spec.metrics, *spec.assumptions]:
        kind = "metric" if isinstance(item, Metric) else "assumption"
        location = item.id
        if not item.source.strip() or not item.evidence_tag.strip():
            problems += 1
            findings.append(
                Finding(
                    check_id="UNCITED-CONSTANT",
                    status="fail",
                    category="analysis",
                    location=location,
                    message=f"{kind.capitalize()} '{item.name}' has no source or evidence tag.",
                    fix="Every constant needs a source and an evidence tag, or it fails the run.",
                )
            )
            continue
        evidence = catalog.get(item.evidence_tag)
        if evidence is None:
            problems += 1
            findings.append(
                Finding(
                    check_id="EVIDENCE-UNKNOWN",
                    status="fail",
                    category="analysis",
                    location=location,
                    message=f"{kind.capitalize()} '{item.name}' cites unknown tag '{item.evidence_tag}'.",
                )
            )
        elif not evidence.source.strip():
            problems += 1
            findings.append(
                Finding(
                    check_id="EVIDENCE-EMPTY",
                    status="fail",
                    category="analysis",
                    location=item.evidence_tag,
                    message=f"Evidence tag '{item.evidence_tag}' has an empty source.",
                )
            )
    if problems == 0:
        findings.append(
            Finding(
                check_id="UNCITED-CONSTANT",
                status="pass",
                category="analysis",
                location="spec",
                message="Every metric and assumption carries a source and a known evidence tag.",
            )
        )
    return findings


def _benchmarks(spec: DeckSpec, store: BenchmarkStore) -> list[Finding]:
    findings: list[Finding] = []
    as_of = date.fromisoformat(spec.validation.as_of or spec.meta.date)
    for metric in spec.metrics:
        key = metric.benchmark_key or metric.id
        candidates = [
            item
            for item in store.candidates(key)
            if _segment_ok(item.segment, metric.segment)
        ]
        if not candidates:
            if metric.require_benchmark:
                findings.append(
                    Finding(
                        check_id="BENCH-MISSING",
                        status="warn",
                        category="analysis",
                        location=metric.id,
                        message=f"No benchmark is stored for '{key}' in segment '{metric.segment or 'any'}'.",
                        fix="Import a range before this number is used in a decision.",
                    )
                )
            continue
        chosen = _choose_benchmark(candidates, as_of)
        captured = date.fromisoformat(chosen.date_captured)
        age = (as_of - captured).days
        if age > spec.validation.stale_after_days:
            findings.append(
                Finding(
                    check_id="BENCH-STALE",
                    status="warn",
                    category="analysis",
                    location=metric.id,
                    message=(
                        f"Benchmark for '{key}' was captured {chosen.date_captured}, "
                        f"{age} days before {as_of.isoformat()}."
                    ),
                    evidence=chosen.source,
                    fix="Refresh the range or label the slide as using an old band.",
                )
            )
        try:
            converted = convert(metric.value, metric.unit, chosen.unit)
        except UnitError as exc:
            findings.append(
                Finding(
                    check_id="BENCH-UNIT",
                    status="fail",
                    category="analysis",
                    location=metric.id,
                    message=str(exc),
                    fix="Use a benchmark stored in a convertible unit.",
                )
            )
            continue
        evidence = (
            f"{metric.value:g} {metric.unit} = {converted:.4g} {chosen.unit}; "
            f"band {chosen.low:g} to {chosen.high:g}"
            + (f" (typical {chosen.typical:g})" if chosen.typical is not None else "")
            + f"; source: {chosen.source}; captured {chosen.date_captured}"
        )
        if converted < chosen.low or converted > chosen.high:
            findings.append(
                Finding(
                    check_id="BENCH-RANGE",
                    status="fail",
                    category="analysis",
                    location=metric.id,
                    message=(
                        f"{metric.name} is outside the benchmark band "
                        f"({converted:.4g} {chosen.unit} vs {chosen.low:g}–{chosen.high:g})."
                    ),
                    evidence=evidence,
                    fix="Explain the gap on the slide or correct the number.",
                )
            )
        else:
            findings.append(
                Finding(
                    check_id="BENCH-RANGE",
                    status="pass",
                    category="analysis",
                    location=metric.id,
                    message=f"{metric.name} is inside the benchmark band.",
                    evidence=evidence,
                )
            )
    return findings


def _choose_benchmark(candidates: list[Benchmark], as_of: date) -> Benchmark:
    dated = [(date.fromisoformat(item.date_captured), item) for item in candidates]
    eligible = [pair for pair in dated if pair[0] <= as_of] or dated
    return max(eligible, key=lambda pair: pair[0])[1]


def _segment_ok(benchmark_segment: str, metric_segment: str) -> bool:
    if not benchmark_segment.strip() or not metric_segment.strip():
        return True
    return benchmark_segment.casefold() == metric_segment.casefold()


def _priors(spec: DeckSpec, store: BenchmarkStore) -> list[Finding]:
    facts = store.latest_facts(exclude_label=spec.meta.title)
    if not facts:
        return [
            Finding(
                check_id="PRIOR-DRIFT",
                status="pass",
                category="analysis",
                location="priors",
                message="No prior analysis is in the store.",
            )
        ]
    by_key = {(item.kind, item.fact_id, item.segment.casefold()): item for item in facts}
    findings: list[Finding] = []
    matched = False
    for metric in spec.metrics:
        fact = by_key.get(("metric", metric.id, metric.segment.casefold()))
        if fact is None:
            continue
        matched = True
        findings.append(_compare_fact(spec, metric.id, metric.name, metric.value, metric.unit, metric.prior_tolerance, fact))
    for assumption in spec.assumptions:
        fact = by_key.get(("assumption", assumption.id, assumption.segment.casefold()))
        if fact is None:
            continue
        matched = True
        findings.append(
            _compare_fact(
                spec,
                assumption.id,
                assumption.name,
                assumption.value,
                assumption.unit,
                assumption.prior_tolerance,
                fact,
            )
        )
    if not matched:
        findings.append(
            Finding(
                check_id="PRIOR-DRIFT",
                status="pass",
                category="analysis",
                location="priors",
                message="Prior analyses are stored, and none share an id with this spec.",
            )
        )
    return findings


def _compare_fact(spec, fact_id, name, value, unit, tolerance, fact) -> Finding:
    limit = spec.validation.prior_relative_tolerance if tolerance is None else tolerance
    try:
        previous = convert(fact.value, fact.unit, unit)
    except UnitError as exc:
        return Finding(
            check_id="PRIOR-UNIT",
            status="warn",
            category="analysis",
            location=fact_id,
            message=f"Could not compare '{name}' with {fact.analysis_label}: {exc}",
        )
    if abs(previous) > 1e-12:
        gap = abs(value - previous) / abs(previous)
    else:
        gap = abs(value - previous)
    evidence = (
        f"now {value:g} {unit}; prior {fact.value:g} {fact.unit} "
        f"({previous:.4g} {unit}) in '{fact.analysis_label}'"
    )
    if gap > limit + 1e-12:
        return Finding(
            check_id="PRIOR-DRIFT",
            status="fail",
            category="analysis",
            location=fact_id,
            message=(
                f"{name} moved {gap:.1%} from '{fact.analysis_label}', "
                f"past the {limit:.1%} tolerance."
            ),
            evidence=evidence,
            fix="Call out the change in the action title, or restore the prior number.",
        )
    return Finding(
        check_id="PRIOR-DRIFT",
        status="pass",
        category="analysis",
        location=fact_id,
        message=f"{name} is within {limit:.1%} of '{fact.analysis_label}'.",
        evidence=evidence,
    )


def _bridges(spec: DeckSpec) -> list[Finding]:
    findings: list[Finding] = []
    slides = {slide.id: slide for slide in spec.slides}
    for bridge in spec.bridges:
        total = bridge.start_value + sum(step.delta for step in bridge.steps)
        gap = abs(total - bridge.end_value)
        location = bridge.slide_id or bridge.id
        if gap > bridge.tolerance:
            findings.append(
                Finding(
                    check_id="BRIDGE-SUM",
                    status="fail",
                    category="analysis",
                    location=location,
                    message=(
                        f"Bridge '{bridge.id}' does not reconcile: "
                        f"{bridge.start_value:g} + steps = {total:g}, stated end is {bridge.end_value:g}."
                    ),
                    evidence=bridge.unit,
                    fix="Correct the end point or one of the steps before the slide is shown.",
                )
            )
        else:
            findings.append(
                Finding(
                    check_id="BRIDGE-SUM",
                    status="pass",
                    category="analysis",
                    location=location,
                    message=f"Bridge '{bridge.id}' reconciles to {bridge.end_value:g} {bridge.unit}.",
                )
            )
        slide = slides.get(bridge.slide_id or "")
        if slide is None or slide.chart is None or slide.chart.kind != "waterfall":
            continue
        expected = [bridge.start_value, *[step.delta for step in bridge.steps], bridge.end_value]
        actual = list(slide.chart.series[0].values)
        if len(actual) != len(expected) or any(abs(a - b) > bridge.tolerance for a, b in zip(actual, expected, strict=False)):
            findings.append(
                Finding(
                    check_id="BRIDGE-CHART",
                    status="fail",
                    category="analysis",
                    location=slide.id,
                    message=f"Waterfall on '{slide.id}' does not match bridge '{bridge.id}'.",
                    evidence=f"chart={actual} bridge={expected}",
                    fix="Drive the chart from the bridge so the picture and the math are the same numbers.",
                )
            )
        else:
            findings.append(
                Finding(
                    check_id="BRIDGE-CHART",
                    status="pass",
                    category="analysis",
                    location=slide.id,
                    message=f"Waterfall on '{slide.id}' matches bridge '{bridge.id}'.",
                )
            )
    return findings


def _percents(spec: DeckSpec) -> list[Finding]:
    findings: list[Finding] = []
    for group in spec.percent_groups:
        total = sum(item.value for item in group.items)
        gap = abs(total - group.expected_total)
        if gap > group.tolerance:
            findings.append(
                Finding(
                    check_id="PCT-SUM",
                    status="fail",
                    category="analysis",
                    location=group.slide_id or group.id,
                    message=(
                        f"'{group.id}' sums to {total:g} {group.unit}, "
                        f"not {group.expected_total:g} (tolerance {group.tolerance:g})."
                    ),
                    fix="Find the missing slice or change the stated total.",
                )
            )
        else:
            findings.append(
                Finding(
                    check_id="PCT-SUM",
                    status="pass",
                    category="analysis",
                    location=group.slide_id or group.id,
                    message=f"'{group.id}' sums to {total:g} {group.unit}.",
                )
            )
    return findings


def _model_links(spec: DeckSpec) -> list[Finding]:
    if spec.model is None:
        return []
    findings: list[Finding] = []
    metrics = {metric.id: metric for metric in spec.metrics}
    for key, item in spec.model.inputs.items():
        metric = metrics.get(key)
        if metric is None:
            continue
        findings.append(_same_number("MODEL-LINK", key, metric.value, metric.unit, item.value, item.unit or metric.unit))
    if spec.model.capex is not None and spec.model.capex_metric in metrics:
        metric = metrics[spec.model.capex_metric]
        findings.append(
            _same_number(
                "MODEL-CAPEX",
                metric.id,
                metric.value,
                metric.unit,
                spec.model.capex,
                spec.model.capex_unit or metric.unit,
            )
        )
    return findings


def _same_number(check_id: str, location: str, left: float, left_unit: str, right: float, right_unit: str) -> Finding:
    try:
        converted = convert(left, left_unit, right_unit)
    except UnitError as exc:
        return Finding(
            check_id=check_id,
            status="fail",
            category="analysis",
            location=location,
            message=str(exc),
        )
    gap = abs(converted - right)
    scale = max(abs(right), 1.0)
    if gap / scale > 1e-6 and gap > 1e-4:
        return Finding(
            check_id=check_id,
            status="fail",
            category="analysis",
            location=location,
            message=f"Spec value {left:g} {left_unit} does not match the model value {right:g} {right_unit}.",
            fix="Use one number in the metric and in the model.",
        )
    return Finding(
        check_id=check_id,
        status="pass",
        category="analysis",
        location=location,
        message=f"Model input '{location}' matches the cited metric.",
    )
