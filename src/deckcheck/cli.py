"""Command line for deckcheck.

``--json`` prints failures and warnings only, plus counts, so an agent can
skip the passes. ``--full`` adds them. Exit 0 when nothing failed, 1 when a
check failed, 2 on usage or spec errors.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from deckcheck.models import DeckcheckError
from deckcheck.pipeline import build, lint_target, refresh_target, validate_target
from deckcheck.report import summary_text, to_json, write_json, write_markdown
from deckcheck.spec import DeckSpec
from deckcheck.store import Benchmark, BenchmarkStore


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except DeckcheckError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except BrokenPipeError:
        return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="deckcheck", description="Build, lint, and validate executive analysis slides.")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="Print the machine-readable report to stdout.")
    common.add_argument("--full", action="store_true", help="Include passing checks in JSON and in the text summary.")
    sub = parser.add_subparsers(dest="command", required=True)

    build_cmd = sub.add_parser("build", parents=[common], help="Render a pptx and write the validation report.")
    build_cmd.add_argument("spec")
    build_cmd.add_argument("--out-dir", type=Path)
    build_cmd.add_argument("--pptx", type=Path)
    build_cmd.add_argument("--db", type=Path)
    build_cmd.add_argument("--fix", action="store_true", help="Autofix deterministic prose and write a .fixed.yaml.")
    build_cmd.add_argument("--report", type=Path, help="Markdown report path.")
    build_cmd.add_argument("--json-file", type=Path, help="JSON report path.")
    build_cmd.set_defaults(func=_build)

    lint_cmd = sub.add_parser("lint", parents=[common], help="Lint a spec or a pptx.")
    lint_cmd.add_argument("path")
    lint_cmd.add_argument("--fix", action="store_true")
    lint_cmd.add_argument("--report", type=Path)
    lint_cmd.add_argument("--json-file", type=Path)
    lint_cmd.set_defaults(func=_lint)

    validate_cmd = sub.add_parser("validate", parents=[common], help="Run analysis checks for a spec.")
    validate_cmd.add_argument("spec")
    validate_cmd.add_argument("--db", type=Path)
    validate_cmd.add_argument("--report", type=Path)
    validate_cmd.add_argument("--json-file", type=Path)
    validate_cmd.set_defaults(func=_validate)

    refresh_cmd = sub.add_parser("refresh", parents=[common], help="Re-read bound sources, update values, and re-render.")
    refresh_cmd.add_argument("spec")
    refresh_cmd.add_argument("--out-dir", type=Path)
    refresh_cmd.add_argument("--in-place", action="store_true")
    refresh_cmd.add_argument("--report", type=Path)
    refresh_cmd.add_argument("--json-file", type=Path)
    refresh_cmd.set_defaults(func=_refresh)

    schema_cmd = sub.add_parser("spec", parents=[common], help="Spec utilities.")
    schema_sub = schema_cmd.add_subparsers(dest="spec_command", required=True)
    schema_show = schema_sub.add_parser("schema", help="Print the JSON schema for a deck spec.")
    schema_show.set_defaults(func=_schema)

    draft_cmd = sub.add_parser(
        "draft",
        parents=[common],
        help="Draft an action title from facts. Offline unless you pass your own client in Python.",
    )
    draft_cmd.add_argument("fact", nargs="+")
    draft_cmd.add_argument("--audience", default="")
    draft_cmd.set_defaults(func=_draft)

    bench = sub.add_parser("benchmarks", parents=[common], help="Maintain the benchmark store.")
    bench_sub = bench.add_subparsers(dest="bench_command", required=True)

    add = bench_sub.add_parser("add", parents=[common])
    add.add_argument("--db", type=Path, required=True)
    add.add_argument("--metric", required=True)
    add.add_argument("--unit", required=True)
    add.add_argument("--low", type=float, required=True)
    add.add_argument("--high", type=float, required=True)
    add.add_argument("--typical", type=float)
    add.add_argument("--segment", default="")
    add.add_argument("--period", default="")
    add.add_argument("--source", required=True)
    add.add_argument("--date", required=True, dest="date_captured")
    add.add_argument("--notes", default="")
    add.set_defaults(func=_bench_add)

    imported = bench_sub.add_parser("import", parents=[common])
    imported.add_argument("file", type=Path)
    imported.add_argument("--db", type=Path, required=True)
    imported.set_defaults(func=_bench_import)

    exported = bench_sub.add_parser("export", parents=[common])
    exported.add_argument("--db", type=Path, required=True)
    exported.add_argument("--out", type=Path, required=True)
    exported.set_defaults(func=_bench_export)

    listing = bench_sub.add_parser("list", parents=[common])
    listing.add_argument("--db", type=Path, required=True)
    listing.add_argument("--metric")
    listing.set_defaults(func=_bench_list)

    ingest = bench_sub.add_parser("ingest", parents=[common], help="Store a spec's metrics as a prior analysis.")
    ingest.add_argument("spec", type=Path)
    ingest.add_argument("--db", type=Path, required=True)
    ingest.add_argument("--label", required=True)
    ingest.set_defaults(func=_bench_ingest)
    return parser


def _build(args: argparse.Namespace) -> int:
    result = build(args.spec, out_dir=args.out_dir, pptx_path=args.pptx, db_path=args.db, fix=args.fix)
    out_dir = args.out_dir or Path(args.spec).parent / "out"
    report_path = args.report or Path(out_dir) / "report.md"
    json_path = args.json_file or Path(out_dir) / "report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    write_markdown(result.report, report_path)
    write_json(result.report, json_path, full=args.full)
    _emit(args, result.report)
    if result.pptx_path:
        print(f"pptx: {result.pptx_path}", file=sys.stderr)
    print(f"report: {report_path}", file=sys.stderr)
    return 1 if result.report.status == "fail" else 0


def _lint(args: argparse.Namespace) -> int:
    result = lint_target(args.path, fix=args.fix)
    if args.report:
        write_markdown(result.report, args.report)
    if args.json_file:
        write_json(result.report, args.json_file, full=args.full)
    _emit(args, result.report)
    return 1 if result.report.status == "fail" else 0


def _validate(args: argparse.Namespace) -> int:
    result = validate_target(args.spec, db_path=args.db)
    if args.report:
        write_markdown(result.report, args.report)
    if args.json_file:
        write_json(result.report, args.json_file, full=args.full)
    _emit(args, result.report)
    return 1 if result.report.status == "fail" else 0


def _refresh(args: argparse.Namespace) -> int:
    result = refresh_target(args.spec, out_dir=args.out_dir, in_place=args.in_place)
    out_dir = args.out_dir or Path(args.spec).parent / "out"
    report_path = args.report or Path(out_dir) / "report.md"
    json_path = args.json_file or Path(out_dir) / "report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    write_markdown(result.report, report_path)
    write_json(result.report, json_path, full=args.full)
    _emit(args, result.report)
    return 1 if result.report.status == "fail" else 0


def _schema(_args: argparse.Namespace) -> int:
    json.dump(DeckSpec.model_json_schema(), sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


def _draft(args: argparse.Namespace) -> int:
    from deckcheck.llm import draft_action_title

    print(draft_action_title(args.fact, audience=args.audience))
    return 0


def _bench_add(args: argparse.Namespace) -> int:
    store = BenchmarkStore(args.db)
    try:
        store.add(
            Benchmark(
                metric=args.metric,
                unit=args.unit,
                low=args.low,
                typical=args.typical,
                high=args.high,
                segment=args.segment,
                period=args.period,
                source=args.source,
                date_captured=args.date_captured,
                notes=args.notes,
            )
        )
    finally:
        store.close()
    print(f"added {args.metric}")
    return 0


def _bench_import(args: argparse.Namespace) -> int:
    store = BenchmarkStore(args.db)
    try:
        count = store.import_yaml(args.file)
    finally:
        store.close()
    print(f"imported {count}")
    return 0


def _bench_export(args: argparse.Namespace) -> int:
    store = BenchmarkStore(args.db)
    try:
        store.export_yaml(args.out)
    finally:
        store.close()
    print(f"wrote {args.out}")
    return 0


def _bench_list(args: argparse.Namespace) -> int:
    store = BenchmarkStore(args.db)
    try:
        rows = store.list(args.metric)
    finally:
        store.close()
    payload = [row.__dict__ for row in rows]
    if args.json:
        json.dump(payload, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        for row in rows:
            typical = "" if row.typical is None else f" typical {row.typical:g}"
            print(
                f"{row.metric}  {row.low:g}–{row.high:g}{typical} {row.unit}  "
                f"[{row.segment or 'any'}]  {row.date_captured}  {row.source}"
            )
    return 0


def _bench_ingest(args: argparse.Namespace) -> int:
    from deckcheck.spec import load_spec

    loaded = load_spec(args.spec)
    store = BenchmarkStore(args.db)
    try:
        count = store.ingest_spec(loaded.spec, args.label)
    finally:
        store.close()
    print(f"ingested {count} facts as {args.label}")
    return 0


def _emit(args: argparse.Namespace, report) -> None:
    if args.json:
        json.dump(to_json(report, full=args.full), sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        print(summary_text(report, full=args.full))
