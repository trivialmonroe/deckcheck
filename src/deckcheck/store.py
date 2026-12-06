"""SQLite benchmark store, with YAML import and export.

Rows answer "what should this cost?": metric, unit, low / typical / high,
segment, period, source, and the date the range was captured.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

import yaml

from deckcheck.models import DeckcheckError
from deckcheck.spec import DeckSpec

_SCHEMA = """
CREATE TABLE IF NOT EXISTS benchmarks (
    id INTEGER PRIMARY KEY,
    metric TEXT NOT NULL,
    unit TEXT NOT NULL,
    low REAL NOT NULL,
    typical REAL,
    high REAL NOT NULL,
    segment TEXT NOT NULL DEFAULT '',
    period TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL,
    date_captured TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    UNIQUE(metric, unit, segment, period, source)
);
CREATE TABLE IF NOT EXISTS analysis_facts (
    id INTEGER PRIMARY KEY,
    analysis_label TEXT NOT NULL,
    kind TEXT NOT NULL,
    fact_id TEXT NOT NULL,
    name TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT NOT NULL,
    segment TEXT NOT NULL DEFAULT '',
    period TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT '',
    evidence_tag TEXT NOT NULL DEFAULT '',
    ingested_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_facts_label ON analysis_facts(analysis_label);
"""


@dataclass(frozen=True)
class Benchmark:
    metric: str
    unit: str
    low: float
    typical: float | None
    high: float
    segment: str
    period: str
    source: str
    date_captured: str
    notes: str


@dataclass(frozen=True)
class AnalysisFact:
    analysis_label: str
    kind: str
    fact_id: str
    name: str
    value: float
    unit: str
    segment: str
    period: str
    source: str
    evidence_tag: str
    ingested_at: str


class BenchmarkStore:
    """A small SQLite file. ``path`` None keeps the database in memory."""

    def __init__(self, path: str | Path | None = None) -> None:
        if path is None:
            self.path: Path | None = None
            self._conn = sqlite3.connect(":memory:")
        else:
            self.path = Path(path)
            if self.path.parent and not self.path.parent.exists():
                self.path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(self.path)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)

    def close(self) -> None:
        self._conn.close()

    def add(self, benchmark: Benchmark) -> None:
        _validate_benchmark(benchmark)
        self._conn.execute(
            """
            INSERT INTO benchmarks
                (metric, unit, low, typical, high, segment, period, source, date_captured, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(metric, unit, segment, period, source) DO UPDATE SET
                low = excluded.low,
                typical = excluded.typical,
                high = excluded.high,
                date_captured = excluded.date_captured,
                notes = excluded.notes
            """,
            (
                _norm(benchmark.metric),
                benchmark.unit.strip(),
                benchmark.low,
                benchmark.typical,
                benchmark.high,
                benchmark.segment.strip(),
                benchmark.period.strip(),
                benchmark.source.strip(),
                benchmark.date_captured,
                benchmark.notes.strip(),
            ),
        )
        self._conn.commit()

    def import_yaml(self, path: str | Path) -> int:
        payload = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        rows = payload.get("benchmarks", payload if isinstance(payload, list) else None)
        if not isinstance(rows, list):
            raise DeckcheckError(f"{path} must contain a 'benchmarks' list")
        count = 0
        for row in rows:
            if not isinstance(row, dict):
                raise DeckcheckError("each benchmark must be a mapping")
            self.add(
                Benchmark(
                    metric=str(row["metric"]),
                    unit=str(row["unit"]),
                    low=float(row["low"]),
                    typical=None if row.get("typical") is None else float(row["typical"]),
                    high=float(row["high"]),
                    segment=str(row.get("segment") or ""),
                    period=str(row.get("period") or ""),
                    source=str(row.get("source") or ""),
                    date_captured=str(row["date_captured"]),
                    notes=str(row.get("notes") or ""),
                )
            )
            count += 1
        return count

    def export_yaml(self, path: str | Path) -> None:
        payload = {"benchmarks": [fact.__dict__ for fact in self.list()]}
        Path(path).write_text(yaml.safe_dump(payload, sort_keys=False, allow_unicode=True), encoding="utf-8")

    def list(self, metric: str | None = None) -> list[Benchmark]:
        if metric:
            rows = self._conn.execute(
                "SELECT * FROM benchmarks WHERE metric = ? ORDER BY date_captured, segment",
                (_norm(metric),),
            ).fetchall()
        else:
            rows = self._conn.execute("SELECT * FROM benchmarks ORDER BY metric, date_captured").fetchall()
        return [_benchmark(row) for row in rows]

    def candidates(self, metric_key: str) -> list[Benchmark]:
        return self.list(metric_key)

    def ingest_spec(self, spec: DeckSpec, label: str) -> int:
        """Replace stored facts for ``label`` with this spec's metrics and assumptions."""
        ingested_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        self._conn.execute("DELETE FROM analysis_facts WHERE analysis_label = ?", (label,))
        rows: list[tuple[object, ...]] = []
        for metric in spec.metrics:
            rows.append(
                (
                    label,
                    "metric",
                    metric.id,
                    metric.name,
                    metric.value,
                    metric.unit,
                    metric.segment,
                    metric.period,
                    metric.source,
                    metric.evidence_tag,
                    ingested_at,
                )
            )
        for assumption in spec.assumptions:
            rows.append(
                (
                    label,
                    "assumption",
                    assumption.id,
                    assumption.name,
                    assumption.value,
                    assumption.unit,
                    assumption.segment,
                    assumption.period,
                    assumption.source,
                    assumption.evidence_tag,
                    ingested_at,
                )
            )
        self._conn.executemany(
            """
            INSERT INTO analysis_facts
                (analysis_label, kind, fact_id, name, value, unit, segment, period, source, evidence_tag, ingested_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        self._conn.commit()
        return len(rows)

    def latest_facts(self, *, exclude_label: str | None = None) -> list[AnalysisFact]:
        query = "SELECT * FROM analysis_facts"
        params: tuple[object, ...] = ()
        if exclude_label is not None:
            query += " WHERE analysis_label != ?"
            params = (exclude_label,)
        rows = self._conn.execute(query, params).fetchall()
        best: dict[tuple[str, str, str], sqlite3.Row] = {}
        for row in rows:
            key = (row["kind"], row["fact_id"], str(row["segment"]).casefold())
            current = best.get(key)
            if current is None or str(row["ingested_at"]) >= str(current["ingested_at"]):
                best[key] = row
        return [_fact(row) for row in best.values()]


def _validate_benchmark(benchmark: Benchmark) -> None:
    date.fromisoformat(benchmark.date_captured)
    if not benchmark.metric.strip():
        raise DeckcheckError("benchmark metric is required")
    if not benchmark.unit.strip():
        raise DeckcheckError(f"benchmark '{benchmark.metric}' needs a unit")
    if not benchmark.source.strip():
        raise DeckcheckError(f"benchmark '{benchmark.metric}' needs a source")
    if benchmark.low > benchmark.high:
        raise DeckcheckError(f"benchmark '{benchmark.metric}' low is above high")
    if benchmark.typical is not None and not benchmark.low <= benchmark.typical <= benchmark.high:
        raise DeckcheckError(f"benchmark '{benchmark.metric}' typical is outside the low/high band")


def _norm(value: str) -> str:
    return " ".join(value.strip().casefold().split())


def _benchmark(row: sqlite3.Row) -> Benchmark:
    typical = row["typical"]
    return Benchmark(
        metric=row["metric"],
        unit=row["unit"],
        low=float(row["low"]),
        typical=None if typical is None else float(typical),
        high=float(row["high"]),
        segment=row["segment"],
        period=row["period"],
        source=row["source"],
        date_captured=row["date_captured"],
        notes=row["notes"],
    )


def _fact(row: sqlite3.Row) -> AnalysisFact:
    return AnalysisFact(
        analysis_label=row["analysis_label"],
        kind=row["kind"],
        fact_id=row["fact_id"],
        name=row["name"],
        value=float(row["value"]),
        unit=row["unit"],
        segment=row["segment"],
        period=row["period"],
        source=row["source"],
        evidence_tag=row["evidence_tag"],
        ingested_at=row["ingested_at"],
    )
