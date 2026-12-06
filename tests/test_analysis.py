from __future__ import annotations

from deckcheck.analysis import validate_loaded
from deckcheck.spec import load_spec
from deckcheck.store import Benchmark, BenchmarkStore
from tests.conftest import base_spec, write_spec


def _ids(findings, status=None):
    return {
        (item.check_id, item.location)
        for item in findings
        if status is None or item.status == status
    }


def test_benchmark_range_conversion_stale_and_prior(tmp_path):
    payload = base_spec()
    payload["metrics"] = [
        {
            "id": "arpu",
            "name": "ARPU",
            "value": 62,
            "unit": "USD/line/month",
            "segment": "consumer",
            "source": "Plan",
            "evidence_tag": "EV",
            "benchmark_key": "arpu",
            "require_benchmark": True,
        },
        {
            "id": "cts",
            "name": "Cost to serve",
            "value": 46,
            "unit": "USD/line/month",
            "segment": "consumer",
            "source": "Study",
            "evidence_tag": "EV",
            "benchmark_key": "cost_to_serve",
            "require_benchmark": True,
        },
        {
            "id": "churn",
            "name": "Churn",
            "value": 1.1,
            "unit": "percent/month",
            "segment": "consumer",
            "source": "Dashboard",
            "evidence_tag": "EV",
            "benchmark_key": "churn",
            "require_benchmark": True,
        },
    ]
    payload["slides"][1]["relies_on"] = {"metrics": ["arpu"]}
    payload["slides"][1]["claims"][0]["metric_refs"] = ["arpu"]
    prior = base_spec()
    prior["meta"]["title"] = "FY25 plan"
    prior["metrics"] = [
        {
            "id": "cts",
            "name": "Cost to serve",
            "value": 41,
            "unit": "USD/line/month",
            "segment": "consumer",
            "source": "Old plan",
            "evidence_tag": "EV",
        }
    ]
    prior["slides"][1]["relies_on"] = {"metrics": ["cts"]}
    prior["slides"][1]["claims"][0]["metric_refs"] = ["cts"]
    prior["slides"][1]["action_title"] = "The prior cost to serve is $41."
    prior["slides"][1]["bullets"] = ["The prior cost to serve is $41."]
    write_spec(tmp_path / "prior.yaml", prior)
    benches = tmp_path / "benchmarks.yaml"
    benches.write_text(
        "\n".join(
            [
                "benchmarks:",
                "  - metric: arpu",
                "    unit: USD/line/year",
                "    low: 576",
                "    typical: 756",
                "    high: 936",
                "    segment: consumer",
                "    source: Fictional ARPU band",
                '    date_captured: "2025-06-01"',
                "  - metric: cost_to_serve",
                "    unit: USD/line/month",
                "    low: 22",
                "    high: 40",
                "    segment: consumer",
                "    source: Fictional cost band",
                '    date_captured: "2025-06-01"',
                "  - metric: churn",
                "    unit: percent/month",
                "    low: 0.6",
                "    high: 1.8",
                "    segment: consumer",
                "    source: Old churn band",
                '    date_captured: "2022-01-01"',
            ]
        ),
        encoding="utf-8",
    )
    payload["benchmarks_file"] = "benchmarks.yaml"
    payload["prior_specs"] = [{"path": "prior.yaml", "label": "FY25 plan"}]
    payload["bridges"] = [
        {
            "id": "bad",
            "start_value": 46,
            "end_value": 26,
            "unit": "USD/line/month",
            "tolerance": 0.5,
            "steps": [{"label": "A", "delta": -6}, {"label": "B", "delta": -8}, {"label": "C", "delta": -4}],
        },
        {
            "id": "good",
            "start_value": 100,
            "end_value": 50,
            "unit": "people",
            "tolerance": 0.01,
            "steps": [{"label": "A", "delta": -20}, {"label": "B", "delta": -30}],
        },
    ]
    payload["percent_groups"] = [
        {
            "id": "short",
            "items": [{"label": "A", "value": 40}, {"label": "B", "value": 30}, {"label": "C", "value": 20}],
        }
    ]
    payload["model"] = {
        "outcome": "annual_contribution",
        "formula": "homes_passed * takeup * (arpu - cts) * 12",
        "capex": 420000000,
        "solve_for": "takeup",
        "target": 70000000,
        "payback_fail_years": 6,
        "monte_carlo_n": 400,
        "seed": 7,
        "success_threshold": 60000000,
        "inputs": {
            "homes_passed": {"value": 1200000, "low": 1000000, "high": 1400000},
            "takeup": {"value": 0.28, "low": 0.18, "high": 0.36},
            "arpu": {"value": 62, "unit": "USD/line/month", "low": 55, "high": 70},
            "cts": {"value": 46, "unit": "USD/line/month", "low": 32, "high": 52},
        },
    }
    # The model cites arpu and cts, which exist. homes_passed and takeup are inputs only.
    payload["ledger"].append(
        {
            "id": "orphan",
            "statement": "Wholesale rates stay flat.",
            "load_bearing": True,
            "confidence": 0.4,
            "evidence_tag": "EV",
            "test": "",
            "killer": True,
        }
    )
    loaded = load_spec(write_spec(tmp_path / "deck.yaml", payload))
    store = BenchmarkStore(tmp_path / "bench.sqlite")
    try:
        findings, details = validate_loaded(loaded, store)
    finally:
        store.close()
    failed = _ids(findings, "fail")
    warned = _ids(findings, "warn")
    passed = _ids(findings, "pass")
    assert ("BENCH-RANGE", "cts") in failed
    assert ("BENCH-RANGE", "arpu") in passed
    assert ("BENCH-STALE", "churn") in warned
    assert ("PRIOR-DRIFT", "cts") in failed
    assert ("BRIDGE-SUM", "bad") in failed
    assert ("BRIDGE-SUM", "good") in passed
    assert ("PCT-SUM", "short") in failed
    assert ("WWHTBT-BASE", "takeup") in failed
    assert ("PAYBACK", "annual_contribution") in failed
    assert ("WWHTBT-KILLER", "orphan") in failed
    assert ("LEDGER-ORPHAN", "orphan") in failed
    assert ("WWHTBT-TEST", "orphan") in failed
    tornado = details["tornado"]
    assert tornado[0]["input"] == "cts"
    assert details["monte_carlo"]["seed"] == 7
    assert details["monte_carlo"]["p10"] < details["monte_carlo"]["p50"] < details["monte_carlo"]["p90"]
    again = BenchmarkStore(tmp_path / "bench.sqlite")
    try:
        _again_findings, again_details = validate_loaded(loaded, again)
    finally:
        again.close()
    assert again_details["monte_carlo"]["p50"] == details["monte_carlo"]["p50"]


def test_store_yaml_roundtrip_and_reject_bad_band(tmp_path):
    store = BenchmarkStore(tmp_path / "b.sqlite")
    store.add(
        Benchmark(
            metric="Cost to Serve",
            unit="USD/line/month",
            low=22,
            typical=32,
            high=40,
            segment="consumer",
            period="FY26",
            source="Fictional",
            date_captured="2025-06-01",
            notes="",
        )
    )
    exported = tmp_path / "out.yaml"
    store.export_yaml(exported)
    other = BenchmarkStore(tmp_path / "c.sqlite")
    assert other.import_yaml(exported) == 1
    listed = other.list("cost to serve")
    assert listed[0].low == 22
    assert listed[0].metric == "cost to serve"
    store.close()
    other.close()
    broken = BenchmarkStore()
    try:
        try:
            broken.add(
                Benchmark(
                    metric="x",
                    unit="USD",
                    low=5,
                    typical=1,
                    high=4,
                    segment="",
                    period="",
                    source="s",
                    date_captured="2026-01-01",
                    notes="",
                )
            )
            raised = False
        except Exception:
            raised = True
        assert raised
    finally:
        broken.close()


def test_table_schema_flags_a_bad_row(tmp_path):
    payload = base_spec()
    payload["table_schemas"] = {
        "costs": {
            "columns": {
                "market": {"type": "str"},
                "takeup": {"type": "float", "min": 0, "max": 1},
            }
        }
    }
    payload["data_tables"] = [{"id": "builds", "path": "builds.csv", "schema": "costs"}]
    (tmp_path / "builds.csv").write_text("market,takeup\nHarbor,0.2\nBad,1.4\n", encoding="utf-8")
    loaded = load_spec(write_spec(tmp_path / "deck.yaml", payload))
    findings, _details = validate_loaded(loaded, BenchmarkStore())
    failed = [item for item in findings if item.check_id == "TABLE-SCHEMA" and item.status == "fail"]
    assert failed
    assert "1.4" in failed[0].message
