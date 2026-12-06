from __future__ import annotations

import sqlite3
from pathlib import Path

import openpyxl
from openpyxl.workbook.defined_name import DefinedName

from deckcheck.charts import highlight_indexes, recommend_chart
from deckcheck.cli import main
from deckcheck.decision import lint_decision
from deckcheck.models import DeckcheckError
from deckcheck.pipeline import build, refresh_target
from deckcheck.premortem import rank_conditions
from deckcheck.prose import fragment_reason, lint_fragments
from deckcheck.sources import read_source
from deckcheck.spec import DataSource, load_spec
from tests.conftest import EXAMPLE, base_spec, write_spec


def _workbook(path: Path, value: float) -> None:
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Costs"
    sheet["C4"] = value
    book.defined_names.add(DefinedName(name="CostToServe", attr_text="Costs!$C$4"))
    book.save(path)


def test_excel_csv_sql_and_rejected_query(tmp_path: Path):
    _workbook(tmp_path / "model.xlsx", 46)
    (tmp_path / "actuals.csv").write_text("metric,value\npeer,30\n", encoding="utf-8")
    database = tmp_path / "facts.sqlite"
    connection = sqlite3.connect(database)
    connection.execute("CREATE TABLE footprint (year INTEGER, homes INTEGER)")
    connection.execute("INSERT INTO footprint VALUES (2026, 1200000)")
    connection.commit()
    connection.close()
    assert read_source(DataSource(id="a", kind="excel", path="model.xlsx", ref="CostToServe"), tmp_path)[0] == 46
    assert read_source(DataSource(id="b", kind="csv", path="actuals.csv", column="value", match={"metric": "peer"}), tmp_path)[0] == 30
    homes = read_source(
        DataSource(id="c", kind="sql", url="sqlite:///facts.sqlite", query="SELECT homes FROM footprint WHERE year = 2026"),
        tmp_path,
    )
    assert homes[0] == 1_200_000
    try:
        read_source(DataSource(id="d", kind="sql", url="sqlite:///facts.sqlite", query="DELETE FROM footprint"), tmp_path)
        raised = False
    except DeckcheckError:
        raised = True
    assert raised


def test_refresh_updates_a_bound_metric(tmp_path: Path, capsys):
    _workbook(tmp_path / "model.xlsx", 46)
    payload = base_spec()
    payload["data_sources"] = [{"id": "src", "kind": "excel", "path": "model.xlsx", "ref": "CostToServe"}]
    payload["metrics"][0]["binding"] = {"source": "src", "tolerance": 0.01}
    payload["metrics"][0]["value"] = 46
    payload["decision"] = {
        "ask": "Approve the sample.",
        "needed": "Go or no-go.",
        "owner": "Director",
        "deadline": "2026-04-01",
        "recommendation": "The unit deck shows that the sample metric stays at ten dollars.",
    }
    spec = write_spec(tmp_path / "deck.yaml", payload)
    _workbook(tmp_path / "model.xlsx", 52)
    result = refresh_target(spec, out_dir=tmp_path / "out", in_place=True)
    refreshed = load_spec(spec)
    assert refreshed.spec.metrics[0].value == 52
    assert refreshed.spec.metrics[0].binding is not None
    assert refreshed.spec.metrics[0].binding.snapshot is not None
    assert any(item.check_id == "SOURCE-REFRESH" for item in result.findings)
    code = main(["refresh", str(spec), "--out-dir", str(tmp_path / "cli-out"), "--json"])
    assert code in {0, 1}
    assert "counts" in capsys.readouterr().out


def test_missing_decision_block_fails_and_judge_can_clear_a_borderline_slide():
    payload = base_spec()
    payload["slides"].append(
        {
            "id": "watch",
            "layout": "bullets",
            "section": "main",
            "role": "interesting",
            "action_title": "The market is interesting to watch.",
            "bullets": ["Maybe the team should monitor it."],
        }
    )
    spec = load_spec_from_dict(payload)
    failed = {item.check_id for item in lint_decision(spec.spec) if item.status == "fail"}
    assert {"DEC-ASK", "DEC-NEEDED", "DEC-OWNER", "DEC-DEADLINE", "DEC-IMPLICATION"} <= failed

    class Judge:
        def judge(self, text: str, *, question: str) -> str:
            return "implication"

    spec.spec.decision.llm_judge = True
    cleared = [item for item in lint_decision(spec.spec, Judge()) if item.location == "watch"]
    assert cleared and cleared[0].status == "pass"


def test_chart_rules_and_premortem_order():
    from deckcheck.spec import ChartSpec

    ranking = ChartSpec(
        kind="bar",
        unit="homes",
        categories=["A", "B", "C"],
        series=[{"name": "Homes", "values": [1, 3, 2]}],
    )
    assert recommend_chart(ranking, "Markets ranked by homes") == "bar"
    pie = ChartSpec(
        kind="pie",
        unit="percent",
        categories=["A", "B", "C", "D", "E"],
        series=[{"name": "Share", "values": [20, 20, 20, 20, 20]}],
    )
    assert recommend_chart(pie, "Share of spend") == "bar"
    highlighted = highlight_indexes(
        ChartSpec(kind="column", unit="USD", categories=["Us", "Them"], series=[{"name": "Cost", "values": [46, 28]}]),
        "Our run-rate is $46 per line.",
    )
    assert highlighted == {0}
    payload = base_spec()
    payload["ledger"].append(
        {
            "id": "weak",
            "statement": "Take-up misses the plan.",
            "load_bearing": True,
            "confidence": 0.2,
            "evidence_tag": "EV",
            "test": "Run the trial.",
            "killer": True,
            "input_key": "takeup",
        }
    )
    spec = load_spec_from_dict(payload).spec
    ranked = rank_conditions(spec, [{"input": "takeup", "swing": 80}, {"input": "other", "swing": 5}])
    assert ranked[0]["id"] == "weak"


def test_cut_off_sentences_fail_and_the_premortem_table_does_not():
    assert fragment_reason("The three-metro trial shows at least.") == "mid-sentence"
    assert fragment_reason("Cost to serve is the") == "mid-sentence"
    assert fragment_reason("Take-up reaches 28 percent of homes...") == "truncated"
    assert fragment_reason("Take-up must reach 28 percent of homes passed by month 24.") is None
    assert fragment_reason("35%") is None
    assert fragment_reason("Killer, high swing") is None
    payload = base_spec()
    payload["slides"][1]["bullets"] = ["The three-metro trial shows at least."]
    findings = lint_fragments(load_spec_from_dict(payload).spec)
    assert any(item.check_id == "PROSE-FRAGMENT" and item.status == "fail" for item in findings)
    out = Path("/tmp/premortem-check")
    result = build(EXAMPLE, out_dir=out)
    fragments = [item for item in result.findings if item.check_id == "PROSE-FRAGMENT" and item.status == "fail"]
    assert fragments == []
    from pptx import Presentation

    presentation = Presentation(str(result.pptx_path))
    text = "\n".join(
        cell.text
        for slide in presentation.slides
        for shape in slide.shapes
        if shape.has_table
        for cell in shape.table.iter_cells()
    )
    assert "homes passed by month 24." in text
    assert "The three-metro trial shows at least 22 percent by month 12." in text
    assert "shows at least." not in text
    assert "is the input." not in text


def load_spec_from_dict(payload: dict):
    import tempfile

    folder = Path(tempfile.mkdtemp())
    return load_spec(write_spec(folder / "deck.yaml", payload))
