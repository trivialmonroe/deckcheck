"""Bind slide numbers to Excel, CSV, or SQL, and re-read them at validate time.

Build stores a fingerprint and the value it saw. Validate fails when the live
value no longer matches the slide, or when the source file or query changed
after that fingerprint was captured.
"""

from __future__ import annotations

import csv
import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path

from deckcheck.models import DeckcheckError, Finding
from deckcheck.spec import (
    CellValue,
    DataSource,
    DeckSpec,
    LoadedDeck,
    NumberBinding,
    SourceSnapshot,
    cell_plain,
)
from deckcheck.structure import quantities

_NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def lint_sources(loaded: LoadedDeck) -> list[Finding]:
    spec = loaded.spec
    if not spec.data_sources and not _bindings(spec):
        return [
            Finding(
                check_id="SOURCE-COVERAGE",
                status="pass",
                category="analysis",
                location="sources",
                message="This spec does not bind numbers to a source model.",
            )
        ]
    findings: list[Finding] = []
    live = _read_all(loaded)
    for location, binding, displayed in _bindings(spec):
        reading = live.get(binding.source)
        if reading is None:
            findings.append(
                Finding(
                    check_id="SOURCE-MISSING",
                    status="fail",
                    category="analysis",
                    location=location,
                    message=f"Data source '{binding.source}' could not be read.",
                    fix="Check the path, cell, and query, then run deckcheck refresh.",
                )
            )
            continue
        value, fingerprint, error = reading
        if error:
            findings.append(
                Finding(
                    check_id="SOURCE-MISSING",
                    status="fail",
                    category="analysis",
                    location=location,
                    message=error,
                )
            )
            continue
        assert value is not None
        if abs(value - displayed) > binding.tolerance:
            findings.append(
                Finding(
                    check_id="SOURCE-MISMATCH",
                    status="fail",
                    category="analysis",
                    location=location,
                    message=(
                        f"Slide value {displayed:g} does not match source '{binding.source}' "
                        f"which now reads {value:g}."
                    ),
                    evidence=f"tolerance {binding.tolerance:g}",
                    fix="Run deckcheck refresh to pull the source value onto the slide.",
                )
            )
            continue
        if binding.snapshot is None:
            findings.append(
                Finding(
                    check_id="SOURCE-SNAPSHOT",
                    status="warn",
                    category="analysis",
                    location=location,
                    message=f"'{binding.source}' matches {displayed:g} but has no build fingerprint.",
                    fix="Run deckcheck build or deckcheck refresh to store the fingerprint.",
                )
            )
            continue
        if binding.snapshot.fingerprint != fingerprint:
            findings.append(
                Finding(
                    check_id="SOURCE-STALE",
                    status="fail",
                    category="analysis",
                    location=location,
                    message=(
                        f"Source '{binding.source}' changed after the deck was built. "
                        f"The value is still {value:g}, but the fingerprint does not match."
                    ),
                    evidence=f"built {binding.snapshot.fingerprint} live {fingerprint}",
                    fix="Re-read the source with deckcheck refresh before the meeting.",
                )
            )
            continue
        findings.append(
            Finding(
                check_id="SOURCE-MATCH",
                status="pass",
                category="analysis",
                location=location,
                message=f"{displayed:g} still matches '{binding.source}'.",
                evidence=fingerprint,
            )
        )
    findings.extend(_coverage(spec))
    return findings


def refresh_bindings(loaded: LoadedDeck) -> tuple[DeckSpec, list[dict[str, object]]]:
    """Pull live source values onto the spec and refresh fingerprints."""
    spec = loaded.spec.model_copy(deep=True)
    live = _read_all(LoadedDeck(spec, loaded.path))
    changes: list[dict[str, object]] = []
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    def pull(binding: NumberBinding, displayed: float, apply, location: str) -> None:
        reading = live.get(binding.source)
        if reading is None or reading[2] or reading[0] is None:
            return
        value, fingerprint, _error = reading
        assert value is not None
        if abs(value - displayed) > binding.tolerance:
            apply(value)
            changes.append({"location": location, "source": binding.source, "old": displayed, "new": value})
        binding.snapshot = SourceSnapshot(value=value, fingerprint=fingerprint, captured_at=now)

    for metric in spec.metrics:
        if metric.binding:
            pull(metric.binding, metric.value, lambda value, metric=metric: setattr(metric, "value", value), f"metric {metric.id}")
    for slide in spec.slides:
        if slide.title_binding:
            old = _first_number(slide.action_title)
            if old is not None:
                pull(
                    slide.title_binding,
                    old,
                    lambda value, slide=slide, old=old: setattr(
                        slide, "action_title", _replace_number(slide.action_title, old, value)
                    ),
                    f"{slide.id} title",
                )
        for index, bullet in enumerate(slide.bullets, start=1):
            if not bullet.binding:
                continue
            old = _first_number(bullet.text)
            if old is None:
                continue
            pull(
                bullet.binding,
                old,
                lambda value, bullet=bullet, old=old: setattr(bullet, "text", _replace_number(bullet.text, old, value)),
                f"{slide.id} bullet {index}",
            )
        if slide.chart:
            for series in slide.chart.series:
                for index, binding in enumerate(series.bindings):
                    if binding is None:
                        continue
                    old = series.values[index]

                    def apply(value: float, series=series, index=index) -> None:
                        updated = list(series.values)
                        updated[index] = value
                        series.values = updated

                    pull(binding, old, apply, f"{slide.id} {series.name}[{index}]")
        if slide.table:
            for row in slide.table.rows:
                for cell in row:
                    if cell.binding is None or not isinstance(cell.value, (int, float)):
                        continue
                    old = float(cell.value)
                    pull(
                        cell.binding,
                        old,
                        lambda value, cell=cell: setattr(cell, "value", value),
                        f"{slide.id} table",
                    )
    return spec, changes


def _read_all(loaded: LoadedDeck) -> dict[str, tuple[float | None, str, str]]:
    found: dict[str, tuple[float | None, str, str]] = {}
    for source in loaded.spec.data_sources:
        try:
            value, fingerprint = read_source(source, loaded.path.parent)
            found[source.id] = (value, fingerprint, "")
        except DeckcheckError as exc:
            found[source.id] = (None, "", str(exc))
    return found


def read_source(source: DataSource, base: Path) -> tuple[float, str]:
    if source.kind == "excel":
        return _read_excel(source, base)
    if source.kind == "csv":
        return _read_csv(source, base)
    if source.kind == "sql":
        return _read_sql(source, base)
    raise DeckcheckError(f"unknown source kind '{source.kind}'")


def _read_excel(source: DataSource, base: Path) -> tuple[float, str]:
    if not source.path or not source.ref:
        raise DeckcheckError(f"excel source '{source.id}' needs path and ref")
    path = _resolve(base, source.path)
    try:
        import openpyxl
    except ImportError as exc:  # pragma: no cover
        raise DeckcheckError("openpyxl is not installed") from exc
    workbook = openpyxl.load_workbook(path, data_only=True)
    try:
        value = _excel_value(workbook, source.ref)
    finally:
        workbook.close()
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise DeckcheckError(f"excel ref '{source.ref}' is not a number")
    return float(value), _file_fingerprint(path)


def _excel_value(workbook, ref: str) -> object:
    if "!" not in ref:
        defined = workbook.defined_names.get(ref)
        if defined is None:
            raise DeckcheckError(f"named range '{ref}' was not found")
        destinations = list(defined.destinations)
        if not destinations:
            raise DeckcheckError(f"named range '{ref}' has no destination")
        sheet_name, cell = destinations[0]
        return workbook[sheet_name][cell.replace("$", "")].value
    sheet_name, cell = ref.split("!", 1)
    sheet_name = sheet_name.strip("'")
    return workbook[sheet_name][cell.replace("$", "")].value


def _read_csv(source: DataSource, base: Path) -> tuple[float, str]:
    if not source.path or not source.column:
        raise DeckcheckError(f"csv source '{source.id}' needs path and column")
    path = _resolve(base, source.path)
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    chosen = rows
    if source.match:
        chosen = [row for row in rows if all(str(row.get(key, "")) == value for key, value in source.match.items())]
    if source.row is not None:
        if source.row < 0 or source.row >= len(chosen):
            raise DeckcheckError(f"csv source '{source.id}' row {source.row} is out of range")
        chosen = [chosen[source.row]]
    if len(chosen) != 1:
        raise DeckcheckError(f"csv source '{source.id}' matched {len(chosen)} rows")
    raw = chosen[0].get(source.column)
    if raw is None or str(raw).strip() == "":
        raise DeckcheckError(f"csv source '{source.id}' column '{source.column}' is empty")
    return float(str(raw).replace(",", "")), _file_fingerprint(path)


def _read_sql(source: DataSource, base: Path) -> tuple[float, str]:
    if not source.url or not source.query:
        raise DeckcheckError(f"sql source '{source.id}' needs url and query")
    query = _single_select(source.query)
    url, fingerprint = _sql_target(source.url, base, query)
    try:
        from sqlalchemy import create_engine, text
    except ImportError as exc:  # pragma: no cover
        raise DeckcheckError("sqlalchemy is not installed") from exc
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            value = connection.execute(text(query)).scalar()
    finally:
        engine.dispose()
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise DeckcheckError(f"sql source '{source.id}' did not return a number")
    return float(value), fingerprint


def _single_select(query: str) -> str:
    stripped = query.strip().rstrip(";").strip()
    if not stripped.lower().startswith("select"):
        raise DeckcheckError("only a single SELECT query is allowed")
    if ";" in stripped:
        raise DeckcheckError("multiple SQL statements are not allowed")
    return stripped


def _sql_target(url: str, base: Path, query: str) -> tuple[str, str]:
    if url.startswith("sqlite:///"):
        raw = url[len("sqlite:///") :]
        if raw != ":memory:" and not raw.startswith("/"):
            path = _resolve(base, raw)
            url = "sqlite:///" + path.as_posix()
            digest = hashlib.sha256(path.read_bytes() + b"\n" + query.encode()).hexdigest()
            return url, f"sha256:{digest}"
    digest = hashlib.sha256(url.encode() + b"\n" + query.encode()).hexdigest()
    return url, f"sha256:{digest}"


def _coverage(spec: DeckSpec) -> list[Finding]:
    bound = 0
    total = 0
    for slide in spec.slides:
        values = _bound_values(spec, slide)
        for label, number in _displayed_numbers(slide):
            total += 1
            if any(abs(number - candidate) <= 0.05 or _relative(number, candidate) <= 0.005 for candidate in values):
                bound += 1
            else:
                pass
    findings: list[Finding] = []
    if total == 0:
        return [
            Finding(
                check_id="SOURCE-COVERAGE",
                status="pass",
                category="analysis",
                location="sources",
                message="No displayed numbers to bind.",
            )
        ]
    ratio = bound / total
    findings.append(
        Finding(
            check_id="SOURCE-COVERAGE",
            status="pass" if ratio == 1 else "warn",
            category="analysis",
            location="sources",
            message=f"{bound} of {total} displayed numbers are bound to a source ({ratio:.0%}).",
            fix="Bind the remaining numbers with data_sources and a binding." if ratio < 1 else "",
        )
    )
    for slide in spec.slides:
        if not slide.require_bindings:
            continue
        values = _bound_values(spec, slide)
        for label, number in _displayed_numbers(slide):
            if any(abs(number - candidate) <= 0.05 or _relative(number, candidate) <= 0.005 for candidate in values):
                continue
            findings.append(
                Finding(
                    check_id="SOURCE-UNBOUND",
                    status="fail",
                    category="analysis",
                    location=slide.id,
                    message=f"{label} shows {number:g} with no source binding.",
                    fix="Add a binding to the Excel cell, CSV column, or SQL query this number comes from.",
                )
            )
    return findings


def _bindings(spec: DeckSpec) -> list[tuple[str, NumberBinding, float]]:
    rows: list[tuple[str, NumberBinding, float]] = []
    for metric in spec.metrics:
        if metric.binding:
            rows.append((f"metric {metric.id}", metric.binding, metric.value))
    for slide in spec.slides:
        if slide.title_binding:
            number = _first_number(slide.action_title)
            if number is not None:
                rows.append((f"{slide.id} title", slide.title_binding, number))
        for index, bullet in enumerate(slide.bullets, start=1):
            if bullet.binding:
                number = _first_number(bullet.text)
                if number is not None:
                    rows.append((f"{slide.id} bullet {index}", bullet.binding, number))
        if slide.chart:
            for series in slide.chart.series:
                for index, binding in enumerate(series.bindings):
                    if binding is not None:
                        rows.append((f"{slide.id} {series.name}[{index}]", binding, series.values[index]))
        if slide.table:
            for row_index, row in enumerate(slide.table.rows, start=1):
                for column, cell in enumerate(row):
                    if isinstance(cell, CellValue) and cell.binding and isinstance(cell.value, (int, float)):
                        rows.append((f"{slide.id} r{row_index}c{column}", cell.binding, float(cell.value)))
    return rows


def _bound_values(spec: DeckSpec, slide) -> list[float]:
    values: list[float] = []
    for metric_id in slide.relies_on.metrics:
        metric = next((item for item in spec.metrics if item.id == metric_id), None)
        if metric and metric.binding:
            values.append(metric.value)
    if slide.title_binding:
        number = _first_number(slide.action_title)
        if number is not None:
            values.append(number)
    for bullet in slide.bullets:
        if bullet.binding:
            number = _first_number(bullet.text)
            if number is not None:
                values.append(number)
    if slide.chart:
        for series in slide.chart.series:
            for index, binding in enumerate(series.bindings):
                if binding is not None:
                    values.append(series.values[index])
    if slide.table:
        for row in slide.table.rows:
            for cell in row:
                if isinstance(cell, CellValue) and cell.binding and isinstance(cell.value, (int, float)):
                    values.append(float(cell.value))
    return values


def _displayed_numbers(slide) -> list[tuple[str, float]]:
    found: list[tuple[str, float]] = []
    for label, text in (("title", slide.action_title), ("subtitle", slide.subtitle or "")):
        for token in quantities(text):
            number = _parse_token(token)
            if number is not None:
                found.append((label, number))
    for index, bullet in enumerate(slide.bullets, start=1):
        for token in quantities(bullet.text):
            number = _parse_token(token)
            if number is not None:
                found.append((f"bullet {index}", number))
    if slide.chart:
        for series in slide.chart.series:
            for index, value in enumerate(series.values):
                found.append((f"{series.name}[{index}]", float(value)))
    if slide.table:
        for row in slide.table.rows:
            for cell in row:
                plain = cell_plain(cell)
                if isinstance(plain, bool):
                    continue
                if isinstance(plain, (int, float)):
                    found.append(("table", float(plain)))
    return found


def _parse_token(token: str) -> float | None:
    match = _NUMBER.search(token)
    if not match:
        return None
    value = float(match.group(0).replace(",", ""))
    if re.search(r"million", token, re.I):
        value *= 1_000_000
    elif re.search(r"billion", token, re.I):
        value *= 1_000_000_000
    return value


def _first_number(text: str) -> float | None:
    for token in quantities(text):
        number = _parse_token(token)
        if number is not None:
            return number
    return None


def _replace_number(text: str, old: float, new: float) -> str:
    for token in quantities(text):
        parsed = _parse_token(token)
        if parsed is None or abs(parsed - old) > max(0.05, abs(old) * 0.001):
            continue
        if abs(new) >= 1000 and float(new).is_integer():
            rendered = f"{new:,.0f}"
        elif float(new).is_integer():
            rendered = str(int(new))
        else:
            rendered = f"{new:g}"
        if "$" in token:
            rendered = "$" + rendered
        if re.search(r"million", token, re.I):
            rendered = f"{new / 1_000_000:g} million"
            if "$" in token:
                rendered = "$" + rendered
        return text.replace(token, rendered, 1)
    return text


def _file_fingerprint(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _resolve(base: Path, relative: str) -> Path:
    path = Path(relative)
    if not path.is_absolute():
        path = base / path
    if not path.is_file():
        raise DeckcheckError(f"source file not found: {path}")
    return path


def _relative(left: float, right: float) -> float:
    scale = max(abs(right), 1.0)
    return abs(left - right) / scale
