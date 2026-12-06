"""Render a deck spec to an editable pptx.

The built-in theme is a widescreen consulting layout: action title, one exhibit,
source footer. A corporate template, when given, supplies the page size and
slide master. Content is drawn in text boxes so the deck does not depend on
placeholder names inside the template.
"""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

from deckcheck.charts import highlight_indexes
from deckcheck.models import DeckcheckError
from deckcheck.spec import ChartSpec, DeckSpec, SlideSpec, cell_plain

NAVY = RGBColor(0x0B, 0x1F, 0x33)
CRIMSON = RGBColor(0x8C, 0x2F, 0x39)
INK = RGBColor(0x1C, 0x28, 0x33)
SLATE = RGBColor(0x5C, 0x6B, 0x73)
RULE = RGBColor(0xD5, 0xDD, 0xE0)
PALE = RGBColor(0xF4, 0xF6, 0xF8)
GREEN = RGBColor(0x1F, 0x7A, 0x4D)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
GOLD = RGBColor(0xC4, 0x8A, 0x3A)
MUTED = RGBColor(0xC5, 0xCD, 0xD1)
FONT = "Calibri"

_CHART_TYPES = {
    "column": XL_CHART_TYPE.COLUMN_CLUSTERED,
    "bar": XL_CHART_TYPE.BAR_CLUSTERED,
    "line": XL_CHART_TYPE.LINE,
    "pie": XL_CHART_TYPE.PIE,
}
_POINT_COLORS = (NAVY, CRIMSON, GREEN, GOLD, SLATE)
_REL_ID = qn("r:id")


def render_deck(spec: DeckSpec, path: str | Path, template: str | Path | None = None) -> Path:
    """Write ``spec`` to ``path`` and return that path."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if template is not None:
        template_path = Path(template)
        if not template_path.is_file():
            raise DeckcheckError(f"template not found: {template_path}")
        presentation = Presentation(str(template_path))
        _drop_slides(presentation)
    else:
        presentation = Presentation()
        presentation.slide_width = Inches(13.333333)
        presentation.slide_height = Inches(7.5)
        presentation.core_properties.subject = "deckcheck-builtin"
    presentation.core_properties.title = spec.meta.title
    presentation.core_properties.author = spec.meta.author
    presentation.core_properties.category = spec.meta.classification
    blank = _blank_layout(presentation)
    sections = {section.id: section for section in spec.storyline.sections}
    total = len(spec.slides)
    for index, slide_spec in enumerate(spec.slides, start=1):
        slide = presentation.slides.add_slide(blank)
        _silence_placeholders(slide)
        section = sections.get(slide_spec.section) if slide_spec.section else None
        if slide_spec.layout == "title":
            _render_title(slide, presentation, spec, slide_spec)
        elif slide_spec.layout == "section":
            _render_section(slide, presentation, slide_spec, section.title if section else "")
        else:
            if slide_spec.layout == "premortem" or slide_spec.role == "premortem":
                kicker = "PRE-MORTEM"
            else:
                kicker = "APPENDIX" if slide_spec.layout == "appendix" or (slide_spec.section or "") == "appendix" else ""
                if section and not kicker:
                    kicker = section.title.upper()
                elif section and kicker:
                    kicker = f"APPENDIX  ·  {section.title.upper()}"
            _content_chrome(slide, presentation, slide_spec, spec, kicker, index, total)
            _render_body(slide, presentation, slide_spec)
        _write_notes(slide, slide_spec)
    presentation.save(str(destination))
    return destination


def write_corporate_template(path: str | Path, *, width_in: float = 13.333333, height_in: float = 7.5) -> Path:
    """Write a small corporate template: page size, master mark, disposable slide."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    presentation = Presentation()
    presentation.slide_width = Inches(width_in)
    presentation.slide_height = Inches(height_in)
    presentation.core_properties.subject = "northline-corporate-template"
    presentation.core_properties.title = "Northline Communications template"
    presentation.core_properties.author = "Northline Communications (fictional)"
    presentation.core_properties.keywords = "NORTHLINE_MARK"
    slide = presentation.slides.add_slide(_blank_layout(presentation))
    _text(
        slide,
        Inches(0.6),
        Inches(3.0),
        Inches(8),
        Inches(0.5),
        "Template slide — discarded at build time.",
        size=14,
        color=SLATE,
    )
    presentation.save(str(destination))
    return destination


def _drop_slides(presentation: Presentation) -> None:
    slide_ids = presentation.slides._sldIdLst
    for slide_id in list(slide_ids):
        rel_id = getattr(slide_id, "rId", None) or slide_id.get(_REL_ID)
        presentation.part.drop_rel(rel_id)
        slide_ids.remove(slide_id)


def _blank_layout(presentation: Presentation):
    for layout in presentation.slide_layouts:
        if layout.name.strip().casefold() == "blank":
            return layout
    return min(presentation.slide_layouts, key=lambda item: len(item.placeholders))


def _silence_placeholders(slide) -> None:
    for shape in list(getattr(slide, "placeholders", [])):
        if getattr(shape, "has_text_frame", False):
            shape.text_frame.text = ""


def _size(presentation: Presentation) -> tuple[float, float]:
    return presentation.slide_width / 914400, presentation.slide_height / 914400


def _render_title(slide, presentation: Presentation, spec: DeckSpec, slide_spec: SlideSpec) -> None:
    width, height = _size(presentation)
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, presentation.slide_width, Inches(0.12))
    _fill(bar, CRIMSON)
    _text(
        slide,
        Inches(0.55),
        Inches(1.7),
        Inches(width - 1.1),
        Inches(1.6),
        slide_spec.action_title,
        size=34,
        bold=True,
        color=NAVY,
    )
    if slide_spec.subtitle:
        _text(slide, Inches(0.55), Inches(3.45), Inches(width - 1.4), Inches(0.9), slide_spec.subtitle, size=18, color=INK)
    meta = "  ·  ".join(
        part
        for part in (spec.meta.audience, spec.meta.author, spec.meta.date, spec.meta.classification)
        if part
    )
    _text(slide, Inches(0.55), Inches(height - 0.7), Inches(width - 1.1), Inches(0.4), meta, size=12, color=SLATE)


def _render_section(slide, presentation: Presentation, slide_spec: SlideSpec, section_title: str) -> None:
    width, _height = _size(presentation)
    accent = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(0.12), presentation.slide_height)
    _fill(accent, CRIMSON)
    _text(slide, Inches(0.6), Inches(2.3), Inches(width - 1.3), Inches(1.1), slide_spec.action_title, size=32, bold=True, color=NAVY)
    subtitle = slide_spec.subtitle or section_title
    if subtitle and subtitle != slide_spec.action_title:
        _text(slide, Inches(0.6), Inches(3.5), Inches(width - 1.5), Inches(0.8), subtitle, size=16, color=SLATE)


def _content_chrome(slide, presentation, slide_spec: SlideSpec, spec: DeckSpec, kicker: str, index: int, total: int) -> None:
    width, height = _size(presentation)
    accent = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(0.08), presentation.slide_height)
    _fill(accent, CRIMSON)
    if kicker:
        _text(slide, Inches(0.42), Inches(0.26), Inches(width - 0.9), Inches(0.28), kicker, size=12, bold=True, color=CRIMSON)
    _text(
        slide,
        Inches(0.42),
        Inches(0.54),
        Inches(width - 0.85),
        Inches(0.95),
        slide_spec.action_title,
        size=22,
        bold=True,
        color=NAVY,
    )
    rule = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.42), Inches(1.52), Inches(width - 0.84), Emu(8000))
    _fill(rule, RULE)
    _footer(slide, presentation, slide_spec, spec, index, total, width, height)


def _footer(slide, presentation, slide_spec: SlideSpec, spec: DeckSpec, index: int, total: int, width: float, height: float) -> None:
    top = Inches(height - 0.40)
    rule = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.42), Inches(height - 0.48), Inches(width - 0.84), Emu(7000))
    _fill(rule, RULE)
    if slide_spec.sources:
        label = "Source: " + "; ".join(source.label for source in slide_spec.sources)
    else:
        label = "Source: none stated"
    _text(slide, Inches(0.42), top, Inches(max(width - 2.3, 2.0)), Inches(0.32), label, size=10, color=SLATE, anchor=MSO_ANCHOR.MIDDLE)
    _text(
        slide,
        Inches(width - 1.7),
        top,
        Inches(1.2),
        Inches(0.32),
        f"{index}  /  {total}",
        size=10,
        color=SLATE,
        align=PP_ALIGN.RIGHT,
        anchor=MSO_ANCHOR.MIDDLE,
    )


def _render_body(slide, presentation: Presentation, slide_spec: SlideSpec) -> None:
    width, height = _size(presentation)
    left = 0.42
    top = 1.70
    body_width = width - 0.84
    body_height = height - top - 0.62
    if slide_spec.layout == "two_column" and slide_spec.chart is not None:
        column = (body_width - 0.3) / 2
        _bullets(slide, left, top, column, body_height, [bullet.text for bullet in slide_spec.bullets])
        _chart(slide, slide_spec.chart, left + column + 0.3, top, column, body_height, slide_spec.action_title)
        return
    if slide_spec.layout == "two_column" and slide_spec.table is not None:
        column = (body_width - 0.3) / 2
        _bullets(slide, left, top, column, body_height, [bullet.text for bullet in slide_spec.bullets])
        _table(slide, slide_spec, left + column + 0.3, top, column, min(body_height, 0.45 * (len(slide_spec.table.rows) + 1) + 0.2))
        return
    if slide_spec.chart is not None and slide_spec.layout in {"chart", "appendix"}:
        _chart(slide, slide_spec.chart, left, top, body_width, body_height, slide_spec.action_title)
        return
    if slide_spec.table is not None and slide_spec.layout in {"table", "appendix", "premortem"}:
        rows = len(slide_spec.table.rows) + 1
        height = body_height if slide_spec.layout == "premortem" else min(body_height, 0.42 * (rows + 1))
        _table(slide, slide_spec, left, top, body_width, height, premortem=slide_spec.layout == "premortem")
        return
    _bullets(slide, left, top, body_width, body_height, [bullet.text for bullet in slide_spec.bullets])


def _bullets(slide, left: float, top: float, width: float, height: float, bullets: list[str]) -> None:
    if not bullets:
        return
    shape = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    frame = shape.text_frame
    frame.word_wrap = True
    _anchor(frame, MSO_ANCHOR.TOP)
    frame.margin_left = Inches(0.04)
    frame.margin_right = Inches(0.06)
    frame.margin_top = Inches(0.04)
    frame.margin_bottom = Inches(0.04)
    for index, text in enumerate(bullets):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.alignment = PP_ALIGN.LEFT
        paragraph.space_after = Pt(10)
        run = paragraph.add_run()
        run.text = "–  " + text
        run.font.size = Pt(16)
        run.font.name = FONT
        run.font.color.rgb = INK


def _chart(slide, chart_spec: ChartSpec, left: float, top: float, width: float, height: float, title: str = "") -> None:
    if chart_spec.kind == "waterfall":
        _waterfall(slide, chart_spec, left, top, width, height)
        return
    data = CategoryChartData()
    data.categories = list(chart_spec.categories)
    for series in chart_spec.series:
        data.add_series(series.name, list(series.values))
    graphic = slide.shapes.add_chart(
        _CHART_TYPES[chart_spec.kind],
        Inches(left),
        Inches(top),
        Inches(width),
        Inches(height),
        data,
    )
    chart = graphic.chart
    chart.has_title = False
    chart.has_legend = len(chart_spec.series) > 1 or chart_spec.kind == "pie"
    try:
        if chart.has_legend:
            chart.legend.include_in_layout = False
            chart.legend.font.size = Pt(11)
            chart.legend.font.name = FONT
        if chart_spec.kind != "pie":
            chart.value_axis.has_major_gridlines = True
            chart.value_axis.major_gridlines.format.line.color.rgb = RULE
            chart.value_axis.tick_labels.font.size = Pt(11)
            chart.value_axis.tick_labels.font.color.rgb = SLATE
            chart.value_axis.format.line.color.rgb = RULE
            chart.category_axis.tick_labels.font.size = Pt(12)
            chart.category_axis.tick_labels.font.color.rgb = INK
            chart.category_axis.format.line.color.rgb = RULE
            if chart_spec.kind in {"column", "bar"}:
                chart.value_axis.minimum_scale = 0.0 if chart_spec.axis_min is None else chart_spec.axis_min
        if chart_spec.kind in {"column", "bar"} and len(chart.series) == 1 and len(chart_spec.categories) <= 8:
            plot = chart.plots[0]
            plot.has_data_labels = True
            plot.data_labels.font.size = Pt(11)
            plot.data_labels.font.color.rgb = NAVY
            plot.data_labels.font.name = FONT
        hits = highlight_indexes(chart_spec, title)
        for series_index, series in enumerate(chart.series):
            if len(chart.series) == 1 and chart_spec.kind in {"column", "bar", "pie"}:
                for point_index, point in enumerate(series.points):
                    point.format.fill.solid()
                    if hits and point_index not in hits:
                        point.format.fill.fore_color.rgb = MUTED
                    elif hits:
                        point.format.fill.fore_color.rgb = NAVY
                    else:
                        point.format.fill.fore_color.rgb = _POINT_COLORS[point_index % len(_POINT_COLORS)]
            else:
                series.format.fill.solid()
                series.format.fill.fore_color.rgb = _POINT_COLORS[series_index % len(_POINT_COLORS)]
    except Exception:
        # Chart styling differs by chart type. The data is already in the workbook.
        return


def _waterfall(slide, chart_spec: ChartSpec, left: float, top: float, width: float, height: float) -> None:
    values = list(chart_spec.series[0].values)
    totals = list(chart_spec.waterfall_totals or [False] * len(values))
    running = 0.0
    bars: list[tuple[float, float, str]] = []
    for value, is_total in zip(values, totals, strict=True):
        if is_total:
            bars.append((0.0, float(value), "total"))
            running = float(value)
        elif value >= 0:
            bars.append((running, float(value), "up"))
            running += float(value)
        else:
            bars.append((running + float(value), float(-value), "down"))
            running += float(value)
    tops = [base + amount for base, amount, _kind in bars]
    bases = [base for base, _amount, _kind in bars]
    upper = max(tops + [0.0])
    lower = min(bases + [0.0])
    span = upper - lower or 1.0
    plot_top = top + 0.42
    plot_bottom = top + height - 0.58
    plot_height = max(plot_bottom - plot_top, 0.5)

    def y_of(value: float) -> float:
        return plot_bottom - ((value - lower) / span) * plot_height

    count = len(bars)
    gap = width / count
    bar_width = gap * 0.58
    colors = {"total": NAVY, "up": GREEN, "down": CRIMSON}
    for index, ((base, amount, kind), raw) in enumerate(zip(bars, values, strict=True)):
        x = left + gap * index + (gap - bar_width) / 2
        y = y_of(base + amount)
        bar_height = max(y_of(base) - y, 0.03)
        shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(bar_width), Inches(bar_height))
        _fill(shape, colors[kind])
        label = _format_number(raw)
        _text(
            slide,
            Inches(x),
            Inches(y - 0.30),
            Inches(bar_width),
            Inches(0.26),
            label,
            size=12,
            bold=True,
            color=NAVY,
            align=PP_ALIGN.CENTER,
        )
        _text(
            slide,
            Inches(left + gap * index),
            Inches(plot_bottom + 0.06),
            Inches(gap),
            Inches(0.42),
            chart_spec.categories[index],
            size=12,
            color=INK,
            align=PP_ALIGN.CENTER,
        )


def _table(slide, slide_spec: SlideSpec, left: float, top: float, width: float, height: float, *, premortem: bool = False) -> None:
    table_spec = slide_spec.table
    assert table_spec is not None
    rows = len(table_spec.rows) + 1
    cols = len(table_spec.columns)
    graphic = slide.shapes.add_table(rows, cols, Inches(left), Inches(top), Inches(width), Inches(max(height, 0.4 * rows)))
    frame = graphic.table
    widths = _premortem_widths(width, cols) if premortem else [width / cols] * cols
    for index, column_width in enumerate(widths):
        frame.columns[index].width = Inches(column_width)
    data_height = max(height - 0.42, 0.8 * (rows - 1))
    frame.rows[0].height = Inches(0.38)
    for index in range(1, rows):
        frame.rows[index].height = Inches(data_height / max(rows - 1, 1))
    for column, name in enumerate(table_spec.columns):
        _cell(frame.cell(0, column), name, fill=NAVY, color=WHITE, bold=True, size=12)
    for row_index, row in enumerate(table_spec.rows, start=1):
        fill = PALE if row_index % 2 == 0 else WHITE
        for column, value in enumerate(row):
            plain = cell_plain(value)
            _cell(
                frame.cell(row_index, column),
                "" if plain is None else str(plain),
                fill=fill,
                color=INK,
                bold=False,
                size=13 if premortem else 12,
            )


def _premortem_widths(width: float, cols: int) -> list[float]:
    if cols != 4:
        return [width / cols] * cols
    risk = width * 0.34
    confidence = width * 0.12
    impact = width * 0.2
    test = width - risk - confidence - impact
    return [risk, confidence, impact, test]


def _cell(cell, text: str, *, fill: RGBColor, color: RGBColor, bold: bool, size: int = 12) -> None:
    cell.text = ""
    cell.fill.solid()
    cell.fill.fore_color.rgb = fill
    cell.text_frame.word_wrap = True
    paragraph = cell.text_frame.paragraphs[0]
    paragraph.alignment = PP_ALIGN.LEFT
    run = paragraph.add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.name = FONT
    run.font.color.rgb = color
    cell.margin_left = Inches(0.08)
    cell.margin_right = Inches(0.08)
    cell.margin_top = Inches(0.06)
    cell.margin_bottom = Inches(0.06)


def _write_notes(slide, slide_spec: SlideSpec) -> None:
    lines: list[str] = []
    if slide_spec.relies_on.metrics:
        lines.append("Metrics: " + ", ".join(slide_spec.relies_on.metrics))
    if slide_spec.relies_on.assumptions:
        lines.append("Assumptions: " + ", ".join(slide_spec.relies_on.assumptions))
    tags = [tag for claim in slide_spec.claims for tag in claim.evidence_tags]
    if tags:
        lines.append("Evidence: " + ", ".join(dict.fromkeys(tags)))
    ledger = [item for claim in slide_spec.claims for item in claim.ledger_ids]
    if ledger:
        lines.append("Ledger: " + ", ".join(dict.fromkeys(ledger)))
    if slide_spec.notes:
        lines.append(slide_spec.notes)
    if lines:
        notes = slide.notes_slide.notes_text_frame
        notes.text = "\n".join(lines)


def _text(
    slide,
    left,
    top,
    width,
    height,
    text: str,
    *,
    size: int,
    bold: bool = False,
    color: RGBColor = INK,
    align=PP_ALIGN.LEFT,
    anchor=MSO_ANCHOR.TOP,
) -> None:
    shape = slide.shapes.add_textbox(left, top, width, height)
    frame = shape.text_frame
    frame.word_wrap = True
    frame.margin_left = Inches(0.04)
    frame.margin_right = Inches(0.04)
    frame.margin_top = Inches(0.02)
    frame.margin_bottom = Inches(0.02)
    _anchor(frame, anchor)
    paragraph = frame.paragraphs[0]
    paragraph.alignment = align
    run = paragraph.add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.name = FONT
    run.font.color.rgb = color


def _anchor(frame, anchor) -> None:
    values = {MSO_ANCHOR.TOP: "t", MSO_ANCHOR.MIDDLE: "ctr", MSO_ANCHOR.BOTTOM: "b"}
    frame._txBody.bodyPr.set("anchor", values.get(anchor, "t"))


def _fill(shape, color: RGBColor) -> None:
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()


def _format_number(value: float) -> str:
    if float(value).is_integer() and abs(value) >= 1000:
        return f"{value:,.0f}"
    if float(value).is_integer():
        return str(int(value))
    return f"{value:,.1f}"
