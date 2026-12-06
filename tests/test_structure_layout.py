from __future__ import annotations

from pptx import Presentation
from pptx.util import Inches

from deckcheck.layout import lint_pptx, write_layout_fixture
from deckcheck.render import render_deck, write_corporate_template
from deckcheck.spec import load_spec
from deckcheck.structure import has_verb, lint_structure
from tests.conftest import base_spec, write_spec


def test_verb_heuristic_and_storyline_failures(tmp_path):
    assert has_verb("Peer cost to serve is $18 lower.")
    assert not has_verb("Market overview")
    payload = base_spec()
    payload["storyline"]["sections"].append(
        {"id": "other", "title": "Other", "intent": "Show one number in the same words"}
    )
    payload["slides"].append(
        {
            "id": "topic",
            "layout": "bullets",
            "section": "other",
            "action_title": "Market overview. Another topic label.",
            "bullets": ["No source is attached to the $12 million item."],
        }
    )
    findings = lint_structure(load_spec(write_spec(tmp_path / "deck.yaml", payload)).spec)
    ids = {(item.check_id, item.location, item.status) for item in findings}
    assert ("STRUCT-TITLE", "topic", "fail") in ids
    assert ("STRUCT-ONE", "topic", "fail") in ids
    assert ("NUM-SOURCE", "topic", "fail") in ids
    assert ("STRUCT-MECE", "main/other", "warn") in ids
    assert ("STRUCT-TITLE", "body", "pass") in ids
    assert ("NUM-SOURCE", "body", "pass") in ids


def test_layout_fixture_flags_geometry_and_clean_render_does_not(tmp_path):
    bad = tmp_path / "bad.pptx"
    write_layout_fixture(bad)
    bad_findings = lint_pptx(bad)
    bad_ids = {item.check_id for item in bad_findings if item.status == "fail"}
    assert {"LAYOUT-OVERFLOW", "LAYOUT-COLLISION", "LAYOUT-OFFSLIDE", "LAYOUT-FONT"} <= bad_ids

    spec = load_spec(write_spec(tmp_path / "deck.yaml", base_spec()))
    pptx = tmp_path / "clean.pptx"
    render_deck(spec.spec, pptx)
    clean = lint_pptx(pptx, spec.spec.style)
    assert not any(item.status == "fail" and item.check_id.startswith("LAYOUT-") for item in clean)
    presentation = Presentation(str(pptx))
    assert len(presentation.slides) == 2
    joined = "\n".join(shape.text_frame.text for slide in presentation.slides for shape in slide.shapes if shape.has_text_frame)
    assert "The sample value is $10." in joined
    assert "Source: Unit source" in joined


def test_template_sets_page_size(tmp_path):
    template = tmp_path / "template.pptx"
    write_corporate_template(template, width_in=12.2, height_in=6.8)
    spec = load_spec(write_spec(tmp_path / "deck.yaml", base_spec()))
    output = tmp_path / "out.pptx"
    render_deck(spec.spec, output, template)
    presentation = Presentation(str(output))
    assert presentation.slide_width == Inches(12.2)
    assert presentation.core_properties.subject == "northline-corporate-template"
    assert presentation.core_properties.keywords == "NORTHLINE_MARK"
    assert len(presentation.slides) == 2
