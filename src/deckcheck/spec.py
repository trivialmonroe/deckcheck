"""Typed deck spec. YAML and JSON both load into the same models."""

from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from deckcheck.models import DeckcheckError

Layout = Literal["title", "section", "summary", "bullets", "chart", "table", "two_column", "appendix", "premortem"]
ChartKind = Literal["bar", "column", "line", "waterfall", "pie"]
SlideRole = Literal["content", "recommendation", "interesting", "premortem"]


class SpecModel(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


def _finite(value: float, label: str = "value") -> float:
    if not math.isfinite(value):
        raise ValueError(f"{label} must be a finite number")
    return value


class DeckMeta(SpecModel):
    title: str
    author: str = ""
    date: str = Field(description="ISO date the deck is speaking as of. Also the benchmark as-of date.")
    audience: str = ""
    classification: str = "Internal — fictional"
    template: str | None = Field(default=None, description="Optional corporate .pptx used as the theme and page size.")
    lexicon: str | None = Field(default=None, description="Optional YAML lexicon that replaces built-in prose lists.")

    @field_validator("date")
    @classmethod
    def _iso_date(cls, value: str) -> str:
        date.fromisoformat(value)
        return value


class StyleSpec(SpecModel):
    min_title_pt: float = 18
    min_body_pt: float = 12
    min_footer_pt: float = 9
    max_slide_words: int = 90
    warn_slide_words: int = 70
    max_bullets: int = 6
    hard_max_bullets: int = 8
    mece_jaccard_warn: float = 0.6


class ValidationSpec(SpecModel):
    stale_after_days: int = 548
    prior_relative_tolerance: float = 0.05
    as_of: str | None = None

    @field_validator("as_of")
    @classmethod
    def _iso(cls, value: str | None) -> str | None:
        if value:
            date.fromisoformat(value)
        return value


class Section(SpecModel):
    id: str
    title: str
    intent: str = Field(description="What this section is allowed to argue. Used for the overlap check.")


class Storyline(SpecModel):
    governing_thought: str = Field(description="The one-sentence answer, in the pyramid's top box.")
    sections: list[Section] = Field(min_length=1)


class Evidence(SpecModel):
    tag: str
    source: str
    locator: str = ""
    date: str = ""
    notes: str = ""

    @field_validator("date")
    @classmethod
    def _iso(cls, value: str) -> str:
        if value:
            date.fromisoformat(value)
        return value


class Assumption(SpecModel):
    id: str
    name: str
    value: float
    unit: str
    source: str = ""
    evidence_tag: str = ""
    segment: str = ""
    period: str = ""
    notes: str = ""
    prior_tolerance: float | None = None

    @field_validator("value")
    @classmethod
    def _value(cls, value: float) -> float:
        return _finite(value)


class Metric(SpecModel):
    id: str
    name: str
    value: float
    unit: str
    source: str = ""
    evidence_tag: str = ""
    segment: str = ""
    period: str = ""
    benchmark_key: str | None = Field(
        default=None,
        description="Benchmark store key. Defaults to the metric id.",
    )
    require_benchmark: bool = False
    prior_tolerance: float | None = None
    binding: NumberBinding | None = None

    @field_validator("value")
    @classmethod
    def _value(cls, value: float) -> float:
        return _finite(value)


class BridgeStep(SpecModel):
    label: str
    delta: float


class Bridge(SpecModel):
    id: str
    start_value: float
    end_value: float
    steps: list[BridgeStep] = Field(min_length=1)
    unit: str
    tolerance: float = 0.05
    slide_id: str | None = None
    source: str = ""
    evidence_tag: str = ""


class PercentItem(SpecModel):
    label: str
    value: float


class PercentGroup(SpecModel):
    id: str
    items: list[PercentItem] = Field(min_length=2)
    expected_total: float = 100
    tolerance: float = 0.1
    unit: str = "percent"
    slide_id: str | None = None
    source: str = ""
    evidence_tag: str = ""


class ModelInput(SpecModel):
    value: float
    unit: str = ""
    low: float | None = None
    high: float | None = None
    distribution: Literal["triangular", "normal"] = "triangular"

    @field_validator("value", "low", "high")
    @classmethod
    def _finite_optional(cls, value: float | None) -> float | None:
        if value is None:
            return None
        return _finite(value)


class AnalysisModel(SpecModel):
    outcome: str
    formula: str = Field(description="Arithmetic over input keys. min, max, and abs only.")
    inputs: dict[str, ModelInput]
    capex: float | None = None
    capex_unit: str = "USD"
    capex_metric: str = "capex"
    solve_for: str | None = None
    target: float | None = Field(default=None, description="Minimum acceptable outcome. Base below this fails.")
    payback_warn_years: float | None = 4
    payback_fail_years: float | None = 6
    monte_carlo_n: int = 2000
    seed: int = 0
    success_threshold: float | None = None


class LedgerCondition(SpecModel):
    id: str
    statement: str
    short_label: str = Field(
        default="",
        description="Optional complete sentence for the pre-mortem. Never a clipped fragment of statement.",
    )
    load_bearing: bool = False
    confidence: float = Field(ge=0, le=1)
    evidence_tag: str = ""
    test: str = ""
    killer: bool = False
    input_key: str | None = None


class SourceSnapshot(SpecModel):
    value: float
    fingerprint: str
    captured_at: str


class NumberBinding(SpecModel):
    """Ties one displayed number to a data source, plus the fingerprint captured at build."""

    source: str
    tolerance: float = 0.01
    snapshot: SourceSnapshot | None = None


class DataSource(SpecModel):
    id: str
    kind: Literal["excel", "csv", "sql"]
    path: str | None = None
    ref: str | None = Field(default=None, description="Excel cell (Sheet!C4) or defined name.")
    row: int | None = None
    column: str | None = None
    match: dict[str, str] | None = None
    url: str | None = None
    query: str | None = None


class DecisionSpec(SpecModel):
    ask: str = ""
    needed: str = ""
    owner: str = ""
    deadline: str = ""
    recommendation: str = ""
    llm_judge: bool = False


class PremortemSpec(SpecModel):
    auto: bool = True
    limit: int = 3


class Bullet(SpecModel):
    text: str
    metric_refs: list[str] = Field(default_factory=list)
    binding: NumberBinding | None = None

    @model_validator(mode="before")
    @classmethod
    def _from_string(cls, value: object) -> object:
        if isinstance(value, str):
            return {"text": value}
        return value


class Source(SpecModel):
    label: str
    url: str | None = None
    date: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _from_string(cls, value: object) -> object:
        if isinstance(value, str):
            return {"label": value}
        return value

    @field_validator("date")
    @classmethod
    def _iso(cls, value: str | None) -> str | None:
        if value:
            date.fromisoformat(value)
        return value


class ChartSeries(SpecModel):
    name: str
    values: list[float]
    unit: str | None = None
    bindings: list[NumberBinding | None] = Field(default_factory=list)


class ChartSpec(SpecModel):
    kind: ChartKind
    categories: list[str] = Field(min_length=1)
    series: list[ChartSeries] = Field(min_length=1)
    unit: str
    title: str | None = None
    waterfall_totals: list[bool] | None = None
    axis_min: float | None = Field(default=None, description="Bar and column charts should leave this unset so the axis starts at zero.")
    highlight: bool = True

    @model_validator(mode="after")
    def _lengths(self) -> ChartSpec:
        for series in self.series:
            if len(series.values) != len(self.categories):
                raise ValueError(f"series '{series.name}' does not match the category count")
            if series.bindings and len(series.bindings) != len(series.values):
                raise ValueError(f"series '{series.name}' bindings must align with its values")
        if self.waterfall_totals is not None and len(self.waterfall_totals) != len(self.categories):
            raise ValueError("waterfall_totals must have one flag per category")
        if self.kind == "waterfall" and len(self.series) != 1:
            raise ValueError("a waterfall chart uses one series of levels and deltas")
        return self


class CellValue(SpecModel):
    value: str | int | float | None = None
    binding: NumberBinding | None = None

    @model_validator(mode="before")
    @classmethod
    def _plain(cls, value: object) -> object:
        if isinstance(value, (str, int, float)) or value is None:
            return {"value": value}
        return value


def cell_plain(cell: CellValue | str | int | float | None) -> str | int | float | None:
    if isinstance(cell, CellValue):
        return cell.value
    return cell


class TableSpec(SpecModel):
    columns: list[str] = Field(min_length=1)
    rows: list[list[CellValue]]
    unit: str | None = None

    @model_validator(mode="after")
    def _width(self) -> TableSpec:
        width = len(self.columns)
        for index, row in enumerate(self.rows, start=1):
            if len(row) != width:
                raise ValueError(f"table row {index} has {len(row)} cells, expected {width}")
        return self


class Claim(SpecModel):
    id: str
    text: str
    evidence_tags: list[str] = Field(default_factory=list)
    ledger_ids: list[str] = Field(default_factory=list)
    metric_refs: list[str] = Field(default_factory=list)


class ReliesOn(SpecModel):
    metrics: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)


class SlideSpec(SpecModel):
    id: str
    layout: Layout
    action_title: str
    section: str | None = None
    subtitle: str | None = None
    bullets: list[Bullet] = Field(default_factory=list)
    chart: ChartSpec | None = None
    table: TableSpec | None = None
    sources: list[Source] = Field(default_factory=list)
    relies_on: ReliesOn = Field(default_factory=ReliesOn)
    claims: list[Claim] = Field(default_factory=list)
    notes: str = ""
    narrative: bool = Field(
        default=True,
        description="False for section labels and source dumps that are not part of the ghost deck.",
    )
    role: SlideRole = "content"
    require_bindings: bool = False
    title_binding: NumberBinding | None = None


class ColumnRule(SpecModel):
    type: Literal["str", "int", "float"] = "str"
    nullable: bool = False
    min: float | None = None
    max: float | None = None
    isin: list[str] | None = None


class TableSchemaSpec(SpecModel):
    columns: dict[str, ColumnRule]


class DataTableRef(SpecModel):
    id: str
    path: str
    schema_name: str = Field(alias="schema")


class PriorRef(SpecModel):
    path: str
    label: str


class DeckSpec(SpecModel):
    meta: DeckMeta
    storyline: Storyline
    style: StyleSpec = Field(default_factory=StyleSpec)
    validation: ValidationSpec = Field(default_factory=ValidationSpec)
    evidence: list[Evidence] = Field(default_factory=list)
    assumptions: list[Assumption] = Field(default_factory=list)
    metrics: list[Metric] = Field(default_factory=list)
    bridges: list[Bridge] = Field(default_factory=list)
    percent_groups: list[PercentGroup] = Field(default_factory=list)
    model: AnalysisModel | None = None
    ledger: list[LedgerCondition] = Field(default_factory=list)
    decision: DecisionSpec = Field(default_factory=DecisionSpec)
    premortem: PremortemSpec = Field(default_factory=PremortemSpec)
    data_sources: list[DataSource] = Field(default_factory=list)
    slides: list[SlideSpec] = Field(min_length=1)
    benchmarks_file: str | None = None
    prior_specs: list[PriorRef] = Field(default_factory=list)
    data_tables: list[DataTableRef] = Field(default_factory=list)
    table_schemas: dict[str, TableSchemaSpec] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _cross_refs(self) -> DeckSpec:
        _unique("metric", [item.id for item in self.metrics])
        _unique("assumption", [item.id for item in self.assumptions])
        _unique("slide", [item.id for item in self.slides])
        _unique("bridge", [item.id for item in self.bridges])
        _unique("percent group", [item.id for item in self.percent_groups])
        _unique("ledger condition", [item.id for item in self.ledger])
        _unique("evidence tag", [item.tag for item in self.evidence])
        _unique("claim", [claim.id for slide in self.slides for claim in slide.claims])
        _unique("section", [item.id for item in self.storyline.sections])
        _unique("data source", [item.id for item in self.data_sources])
        known_sources = {item.id for item in self.data_sources}
        _check_binding(self, known_sources)

        metrics = {item.id for item in self.metrics}
        assumptions = {item.id for item in self.assumptions}
        sections = {item.id for item in self.storyline.sections}
        slides = {item.id for item in self.slides}
        for slide in self.slides:
            if slide.section is not None and slide.section not in sections:
                raise ValueError(f"slide '{slide.id}' references unknown section '{slide.section}'")
            if slide.layout == "chart" and slide.chart is None:
                raise ValueError(f"slide '{slide.id}' is a chart slide without a chart")
            if slide.layout == "table" and slide.table is None:
                raise ValueError(f"slide '{slide.id}' is a table slide without a table")
            if slide.layout == "two_column" and not (slide.bullets and (slide.chart or slide.table)):
                raise ValueError(f"slide '{slide.id}' needs bullets and a chart or table")
            for metric_id in slide.relies_on.metrics:
                if metric_id not in metrics:
                    raise ValueError(f"slide '{slide.id}' relies on unknown metric '{metric_id}'")
            for assumption_id in slide.relies_on.assumptions:
                if assumption_id not in assumptions:
                    raise ValueError(f"slide '{slide.id}' relies on unknown assumption '{assumption_id}'")
        for bridge in self.bridges:
            if bridge.slide_id and bridge.slide_id not in slides:
                raise ValueError(f"bridge '{bridge.id}' references unknown slide '{bridge.slide_id}'")
        for group in self.percent_groups:
            if group.slide_id and group.slide_id not in slides:
                raise ValueError(f"percent group '{group.id}' references unknown slide '{group.slide_id}'")
        if self.model is not None:
            if not self.model.inputs:
                raise ValueError("model.inputs cannot be empty")
            if self.model.solve_for and self.model.solve_for not in self.model.inputs:
                raise ValueError(f"model.solve_for '{self.model.solve_for}' is not an input")
            for condition in self.ledger:
                if condition.input_key and condition.input_key not in self.model.inputs:
                    raise ValueError(
                        f"ledger '{condition.id}' input_key '{condition.input_key}' is not a model input"
                    )
        for table in self.data_tables:
            if table.schema_name not in self.table_schemas:
                raise ValueError(f"data table '{table.id}' references unknown schema '{table.schema_name}'")
        return self


def _check_binding(spec: DeckSpec, known: set[str]) -> None:
    def require(binding: NumberBinding | None, where: str) -> None:
        if binding is not None and binding.source not in known:
            raise ValueError(f"{where} cites unknown data source '{binding.source}'")

    for metric in spec.metrics:
        require(metric.binding, f"metric '{metric.id}'")
    for slide in spec.slides:
        require(slide.title_binding, f"slide '{slide.id}' title")
        for bullet in slide.bullets:
            require(bullet.binding, f"slide '{slide.id}'")
        if slide.chart:
            for series in slide.chart.series:
                for binding in series.bindings:
                    require(binding, f"slide '{slide.id}' series '{series.name}'")
        if slide.table:
            for row in slide.table.rows:
                for cell in row:
                    require(cell.binding, f"slide '{slide.id}' table")


def _unique(label: str, values: list[str]) -> None:
    seen: set[str] = set()
    for value in values:
        if value in seen:
            raise ValueError(f"duplicate {label} id '{value}'")
        seen.add(value)


class LoadedDeck:
    """A spec plus the file it came from, so relative paths stay relative."""

    def __init__(self, spec: DeckSpec, path: Path) -> None:
        self.spec = spec
        self.path = path

    def resolve(self, relative: str) -> Path:
        return (self.path.parent / relative).resolve()


def load_spec(path: str | Path) -> LoadedDeck:
    """Load and validate a YAML or JSON deck spec."""
    spec_path = Path(path)
    if not spec_path.is_file():
        raise DeckcheckError(f"spec not found: {spec_path}")
    raw_text = spec_path.read_text(encoding="utf-8")
    try:
        if spec_path.suffix.lower() == ".json":
            payload = json.loads(raw_text)
        else:
            payload = yaml.safe_load(raw_text)
    except (json.JSONDecodeError, yaml.YAMLError) as exc:
        raise DeckcheckError(f"could not parse {spec_path.name}: {exc}") from exc
    if not isinstance(payload, dict):
        raise DeckcheckError(f"{spec_path.name} must be a mapping at the top level")
    try:
        spec = DeckSpec.model_validate(payload)
    except ValidationError as exc:
        raise DeckcheckError(f"{spec_path.name} failed spec validation:\n{exc}") from exc
    return LoadedDeck(spec, spec_path)


def dump_spec(spec: DeckSpec, path: str | Path) -> None:
    """Write a spec back to YAML or JSON, preserving field aliases."""
    dest = Path(path)
    payload = spec.model_dump(mode="json", by_alias=True)
    if dest.suffix.lower() == ".json":
        dest.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    else:
        dest.write_text(yaml.safe_dump(payload, sort_keys=False, allow_unicode=True), encoding="utf-8")
