"""Pandera checks for the CSV tables a deck cites.

The schema is declared in the deck spec so an analyst can read it next to the
slide. Pandera (MIT) does the actual column checks.
"""

from __future__ import annotations

from deckcheck.models import Finding
from deckcheck.spec import ColumnRule, LoadedDeck, TableSchemaSpec


def lint_tables(loaded: LoadedDeck) -> list[Finding]:
    if not loaded.spec.data_tables:
        return [
            Finding(
                check_id="TABLE-SCHEMA",
                status="pass",
                category="analysis",
                location="tables",
                message="No input tables are attached to this spec.",
            )
        ]
    try:
        import pandas as pd
        import pandera.pandas as pa
        from pandera.errors import SchemaErrors
    except Exception as exc:  # pragma: no cover
        return [
            Finding(
                check_id="TABLE-SCHEMA",
                status="warn",
                category="analysis",
                location="tables",
                message=f"pandera is not importable ({exc}).",
            )
        ]
    findings: list[Finding] = []
    for table in loaded.spec.data_tables:
        path = loaded.resolve(table.path)
        schema_spec = loaded.spec.table_schemas[table.schema_name]
        if not path.is_file():
            findings.append(
                Finding(
                    check_id="TABLE-SCHEMA",
                    status="fail",
                    category="analysis",
                    location=table.id,
                    message=f"Input table not found: {table.path}",
                    fix="Point data_tables.path at a CSV next to the spec.",
                )
            )
            continue
        frame = pd.read_csv(path)
        schema = _schema(pa, schema_spec)
        try:
            schema.validate(frame, lazy=True)
        except SchemaErrors as exc:
            findings.extend(_failures(table.id, exc))
            continue
        findings.append(
            Finding(
                check_id="TABLE-SCHEMA",
                status="pass",
                category="analysis",
                location=table.id,
                message=f"Table '{table.id}' matches schema '{table.schema_name}' ({len(frame)} rows).",
            )
        )
    return findings


def _schema(pa, spec: TableSchemaSpec):
    columns = {}
    dtypes = {"str": str, "int": int, "float": float}
    for name, rule in spec.columns.items():
        columns[name] = pa.Column(
            dtypes[rule.type],
            checks=_checks(pa, rule),
            nullable=rule.nullable,
            coerce=True,
            required=True,
        )
    return pa.DataFrameSchema(columns, strict=False)


def _checks(pa, rule: ColumnRule) -> list:
    checks = []
    if rule.min is not None:
        checks.append(pa.Check.ge(rule.min))
    if rule.max is not None:
        checks.append(pa.Check.le(rule.max))
    if rule.isin:
        checks.append(pa.Check.isin(rule.isin))
    return checks


def _failures(table_id: str, exc) -> list[Finding]:
    findings: list[Finding] = []
    frame = exc.failure_cases
    for _, row in frame.head(8).iterrows():
        column = row.get("column", "")
        check = row.get("check", "")
        case = row.get("failure_case", "")
        index = row.get("index", "")
        findings.append(
            Finding(
                check_id="TABLE-SCHEMA",
                status="fail",
                category="analysis",
                location=table_id,
                message=f"Row {index} column '{column}' failed {check}: {case}.",
                fix="Fix the cell or tighten the story so the table matches the schema.",
                evidence=f"column={column} check={check}",
            )
        )
    if not findings:
        findings.append(
            Finding(
                check_id="TABLE-SCHEMA",
                status="fail",
                category="analysis",
                location=table_id,
                message=f"Table failed schema validation: {exc}",
            )
        )
    return findings
