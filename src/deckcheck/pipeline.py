"""One-command build, lint, and validate."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from deckcheck.analysis import validate_loaded
from deckcheck.decision import DecisionJudge
from deckcheck.layout import lint_pptx
from deckcheck.lexicon import load_lexicon
from deckcheck.models import DeckcheckError, Finding, Report
from deckcheck.premortem import attach_premortem
from deckcheck.prose import autofix_spec, lint_prose, prose_penalty_score
from deckcheck.render import render_deck
from deckcheck.report import make_report
from deckcheck.sources import refresh_bindings
from deckcheck.spec import LoadedDeck, dump_spec, load_spec
from deckcheck.store import BenchmarkStore
from deckcheck.structure import lint_structure
from deckcheck.wrappers import proselint_findings, readability_finding, slop_guard_findings


@dataclass
class BuildResult:
    pptx_path: Path | None
    report: Report
    findings: list[Finding]


def build(
    spec_path: str | Path,
    *,
    out_dir: str | Path | None = None,
    pptx_path: str | Path | None = None,
    db_path: str | Path | None = None,
    fix: bool = False,
    judge: DecisionJudge | None = None,
) -> BuildResult:
    """Render the pptx and run prose, structure, layout, and analysis checks."""
    loaded = load_spec(spec_path)
    lexicon = _lexicon_for(loaded)
    spec = loaded.spec
    autofix: list[Finding] = []
    if fix:
        spec, autofix = autofix_spec(spec, lexicon)
        fixed_path = Path(spec_path).with_name(Path(spec_path).stem + ".fixed.yaml")
        dump_spec(spec, fixed_path)
    spec, pre_details = attach_premortem(spec)
    prose, slop_score = lint_prose(spec, lexicon)
    structure = lint_structure(spec)
    destination_dir = Path(out_dir) if out_dir else Path(spec_path).parent / "out"
    destination_dir.mkdir(parents=True, exist_ok=True)
    output = Path(pptx_path) if pptx_path else destination_dir / f"{_slug(spec.meta.title)}.pptx"
    template = loaded.resolve(spec.meta.template) if spec.meta.template else None
    # Rendering uses the possibly fixed spec, but relative paths still come from the original file.
    render_deck(spec, output, template)
    layout = lint_pptx(output, spec.style)
    analysis_loaded = LoadedDeck(spec, loaded.path)
    store = BenchmarkStore(db_path) if db_path else BenchmarkStore()
    try:
        analysis, details = validate_loaded(
            analysis_loaded,
            store,
            judge=judge,
            premortem_ranked=list(pre_details.get("premortem_ranking") or []),
        )
    finally:
        store.close()
    details["premortem"] = pre_details.get("premortem", details.get("premortem"))
    details["premortem_added"] = bool(pre_details.get("premortem_added"))
    findings = [*autofix, *prose, *structure, *layout, *analysis]
    report = make_report(str(spec_path), findings, prose_score=prose_penalty_score(prose, slop_score), details=details)
    return BuildResult(pptx_path=output, report=report, findings=findings)


def lint_target(path: str | Path, *, fix: bool = False) -> BuildResult:
    """Lint a spec (prose and structure) or a pptx (prose, geometry, source footers)."""
    target = Path(path)
    suffix = target.suffix.lower()
    if suffix in {".yaml", ".yml", ".json"}:
        loaded = load_spec(target)
        lexicon = _lexicon_for(loaded)
        spec = loaded.spec
        extra: list[Finding] = []
        if fix:
            spec, extra = autofix_spec(spec, lexicon)
            dump_spec(spec, target if suffix != ".json" else target)
        prose, slop_score = lint_prose(spec, lexicon)
        findings = [*extra, *prose, *lint_structure(spec)]
        report = make_report(str(target), findings, prose_score=prose_penalty_score(prose, slop_score))
        return BuildResult(pptx_path=None, report=report, findings=findings)
    if suffix == ".pptx":
        text = _pptx_text(target)
        lexicon = load_lexicon(None)
        findings: list[Finding] = []
        slop_score: float | None = None
        if text.strip():
            slide_findings, slop_score = slop_guard_findings(text, target.name)
            findings.extend(slide_findings)
            findings.extend(proselint_findings(text, target.name))
            findings.append(readability_finding(text, lexicon.limits, target.name))
        findings.extend(lint_pptx(target))
        report = make_report(str(target), findings, prose_score=prose_penalty_score(findings, slop_score))
        return BuildResult(pptx_path=target, report=report, findings=findings)
    raise DeckcheckError(f"lint accepts a .yaml, .yml, .json, or .pptx file, not {target.name}")


def validate_target(
    spec_path: str | Path,
    *,
    db_path: str | Path | None = None,
    judge: DecisionJudge | None = None,
) -> BuildResult:
    """Run analysis checks only: benchmarks, priors, bridges, ledger, tables, sources, decision, charts."""
    loaded = load_spec(spec_path)
    spec, pre_details = attach_premortem(loaded.spec)
    prepared = LoadedDeck(spec, loaded.path)
    store = BenchmarkStore(db_path) if db_path else BenchmarkStore()
    try:
        findings, details = validate_loaded(
            prepared,
            store,
            judge=judge,
            premortem_ranked=list(pre_details.get("premortem_ranking") or []),
        )
    finally:
        store.close()
    details["premortem"] = pre_details.get("premortem", details.get("premortem"))
    details["premortem_added"] = bool(pre_details.get("premortem_added"))
    report = make_report(str(spec_path), findings, prose_score=100, details=details)
    return BuildResult(pptx_path=None, report=report, findings=findings)


def refresh_target(
    spec_path: str | Path,
    *,
    out_dir: str | Path | None = None,
    in_place: bool = False,
) -> BuildResult:
    """Re-read bound sources, update the spec, re-render, and report what changed."""
    loaded = load_spec(spec_path)
    updated, changes = refresh_bindings(loaded)
    destination = Path(spec_path) if in_place else Path(spec_path).with_name(Path(spec_path).stem + ".refreshed.yaml")
    dump_spec(updated, destination)
    result = build(destination, out_dir=out_dir)
    result.report.details["refresh"] = changes
    for change in changes:
        result.findings.append(
            Finding(
                check_id="SOURCE-REFRESH",
                status="warn",
                category="analysis",
                location=str(change["location"]),
                message=f"Updated {change['location']} from {change['old']} to {change['new']} via {change['source']}.",
                fix="Review the re-rendered slide before it goes to the meeting.",
            )
        )
    result.report = make_report(
        str(destination),
        result.findings,
        prose_score=result.report.prose_score,
        details=result.report.details,
    )
    return result


def _lexicon_for(loaded: LoadedDeck):
    path = loaded.resolve(loaded.spec.meta.lexicon) if loaded.spec.meta.lexicon else None
    return load_lexicon(path)


def _slug(title: str) -> str:
    import re

    slug = re.sub(r"[^a-z0-9]+", "-", title.casefold()).strip("-")
    return (slug or "deck")[:60]


def _pptx_text(path: Path) -> str:
    from pptx import Presentation

    presentation = Presentation(str(path))
    chunks: list[str] = []
    for slide in presentation.slides:
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False):
                text = shape.text_frame.text.strip()
                if text:
                    chunks.append(text)
    return "\n".join(chunks)
