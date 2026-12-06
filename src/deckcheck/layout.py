"""Geometry checks on a rendered pptx.

Overset (MIT) measures rendered pixels through LibreOffice and poppler, and its
rule codes are still alpha. These checks read the pptx geometry directly so the
library stays offline and hermetic: off-slide frames, estimated overflow,
colliding text boxes, and minimum type sizes. Ideas, not code, come from overset.
"""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

from deckcheck.models import Finding
from deckcheck.spec import StyleSpec

_EMU_PER_INCH = 914400
_OVERLAP = int(0.05 * _EMU_PER_INCH)


def lint_pptx(path: str | Path, style: StyleSpec | None = None) -> list[Finding]:
    """Lint text-frame geometry. ``style`` supplies the font minimums."""
    rules = style or StyleSpec()
    presentation = Presentation(str(path))
    findings: list[Finding] = []
    slide_width = int(presentation.slide_width)
    slide_height = int(presentation.slide_height)
    for index, slide in enumerate(presentation.slides, start=1):
        frames = [_frame(shape) for shape in _iter_shapes(slide.shapes)]
        frames = [frame for frame in frames if frame is not None]
        location = f"slide {index}"
        for frame in frames:
            findings.extend(_off_slide(frame, slide_width, slide_height, location))
            findings.extend(_font(frame, slide_height, rules, location))
            findings.extend(_overflow(frame, location))
        findings.extend(_collisions(frames, location))
        findings.extend(_pptx_source(frames, slide_height, location))
    if not any(item.status == "fail" and item.category == "layout" and item.check_id != "NUM-SOURCE" for item in findings):
        geometry = [item for item in findings if item.check_id.startswith("LAYOUT-")]
        if not any(item.status == "fail" for item in geometry):
            findings.append(
                Finding(
                    check_id="LAYOUT-OK",
                    status="pass",
                    category="layout",
                    location=Path(path).name,
                    message="No off-slide text, overflow, collisions, or undersized type.",
                )
            )
    return findings


def write_layout_fixture(path: str | Path) -> None:
    """Write a deliberately broken slide: overflow, collision, tiny type, off-slide."""
    presentation = Presentation()
    presentation.slide_width = Inches(13.333)
    presentation.slide_height = Inches(7.5)
    layout = min(presentation.slide_layouts, key=lambda item: len(item.placeholders))
    slide = presentation.slides.add_slide(layout)
    _box(
        slide,
        Inches(0.4),
        Inches(0.4),
        Inches(1.1),
        Inches(0.35),
        "This sentence is far too long for a one-inch box and will spill out of the frame on purpose.",
        8,
    )
    _box(slide, Inches(3.0), Inches(2.0), Inches(3.2), Inches(1.0), "Left claim overlaps the right claim.", 14)
    _box(slide, Inches(3.4), Inches(2.2), Inches(3.2), Inches(1.0), "Right claim overlaps the left claim.", 14)
    _box(slide, Inches(12.9), Inches(7.1), Inches(1.5), Inches(0.8), "This box is off the slide.", 14)
    presentation.save(str(path))


def _box(slide, left, top, width, height, text: str, size: int) -> None:
    shape = slide.shapes.add_textbox(left, top, width, height)
    frame = shape.text_frame
    frame.word_wrap = True
    paragraph = frame.paragraphs[0]
    paragraph.alignment = PP_ALIGN.LEFT
    run = paragraph.add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.name = "Calibri"


def _iter_shapes(shapes):
    for shape in shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from _iter_shapes(shape.shapes)
        else:
            yield shape


def _frame(shape) -> dict[str, object] | None:
    if getattr(shape, "has_table", False):
        frames = []
        for cell in shape.table.iter_cells():
            text = cell.text.strip()
            if not text:
                continue
            frames.append(text)
        if not frames:
            return None
        return {
            "text": " ".join(frames),
            "left": int(shape.left),
            "top": int(shape.top),
            "width": int(shape.width),
            "height": int(shape.height),
            "sizes": _sizes_from_table(shape),
            "name": shape.name or "table",
            "margins": (0, 0, 0, 0),
        }
    if not getattr(shape, "has_text_frame", False):
        return None
    text = shape.text_frame.text.strip()
    if not text:
        return None
    text_frame = shape.text_frame
    return {
        "text": text,
        "left": int(shape.left),
        "top": int(shape.top),
        "width": int(shape.width),
        "height": int(shape.height),
        "sizes": _run_sizes(text_frame),
        "name": shape.name or "shape",
        "margins": (
            int(text_frame.margin_left or 0),
            int(text_frame.margin_right or 0),
            int(text_frame.margin_top or 0),
            int(text_frame.margin_bottom or 0),
        ),
    }


def _run_sizes(text_frame) -> list[float]:
    sizes: list[float] = []
    for paragraph in text_frame.paragraphs:
        for run in paragraph.runs:
            if run.font.size is not None:
                sizes.append(float(run.font.size.pt))
    return sizes


def _sizes_from_table(shape) -> list[float]:
    sizes: list[float] = []
    for cell in shape.table.iter_cells():
        sizes.extend(_run_sizes(cell.text_frame))
    return sizes


def _off_slide(frame: dict[str, object], width: int, height: int, location: str) -> list[Finding]:
    slack = int(0.02 * _EMU_PER_INCH)
    left = int(frame["left"])
    top = int(frame["top"])
    right = left + int(frame["width"])
    bottom = top + int(frame["height"])
    if left < -slack or top < -slack or right > width + slack or bottom > height + slack:
        return [
            Finding(
                check_id="LAYOUT-OFFSLIDE",
                status="fail",
                category="layout",
                location=location,
                message=f"Text frame '{frame['name']}' extends past the slide edge.",
                fix="Move the frame inside the margins.",
                evidence=str(frame["text"])[:80],
            )
        ]
    return []


def _font(frame: dict[str, object], slide_height: int, style: StyleSpec, location: str) -> list[Finding]:
    sizes = list(frame["sizes"])
    if not sizes:
        return []
    size = min(float(value) for value in sizes)
    top = int(frame["top"])
    height = int(frame["height"])
    title_band = int(1.65 * _EMU_PER_INCH)
    if top > slide_height * 0.88:
        minimum = style.min_footer_pt
        role = "footer"
    elif top < title_band and height > int(0.6 * _EMU_PER_INCH):
        minimum = style.min_title_pt
        role = "title"
    else:
        minimum = style.min_body_pt
        role = "body"
    if size + 0.05 < minimum:
        return [
            Finding(
                check_id="LAYOUT-FONT",
                status="fail",
                category="layout",
                location=location,
                message=f"{role.capitalize()} text is {size:.0f} pt, below the {minimum:.0f} pt minimum.",
                fix=f"Set the {role} font to at least {minimum:.0f} pt.",
                evidence=str(frame["text"])[:80],
            )
        ]
    return []


def _overflow(frame: dict[str, object], location: str) -> list[Finding]:
    sizes = list(frame["sizes"])
    size = min(sizes) if sizes else 14.0
    margins = frame["margins"]
    assert isinstance(margins, tuple)
    width_in = (int(frame["width"]) - int(margins[0]) - int(margins[1])) / _EMU_PER_INCH
    height_in = (int(frame["height"]) - int(margins[2]) - int(margins[3])) / _EMU_PER_INCH
    if width_in <= 0.2 or height_in <= 0.05:
        return [
            Finding(
                check_id="LAYOUT-OVERFLOW",
                status="fail",
                category="layout",
                location=location,
                message=f"Text frame '{frame['name']}' is too small to hold its copy.",
                evidence=str(frame["text"])[:80],
            )
        ]
    char_width = 0.47 * (size / 72.0)
    chars_per_line = max(1, int(width_in / char_width))
    lines = 0
    for paragraph in str(frame["text"]).splitlines() or [""]:
        words = paragraph.split()
        if not words:
            lines += 1
            continue
        column = 0
        lines += 1
        for word in words:
            needed = len(word) if column == 0 else len(word) + 1
            if column and column + needed > chars_per_line:
                lines += 1
                column = len(word)
            else:
                column += needed
    line_height = (size / 72.0) * 1.2
    needed_height = lines * line_height
    if needed_height > height_in * 1.12:
        return [
            Finding(
                check_id="LAYOUT-OVERFLOW",
                status="fail",
                category="layout",
                location=location,
                message=(
                    f"Text in '{frame['name']}' needs about {needed_height:.2f} in "
                    f"and the frame is {height_in:.2f} in."
                ),
                fix="Shorten the copy or make the frame taller.",
                evidence=str(frame["text"])[:80],
            )
        ]
    return []


def _collisions(frames: list[dict[str, object]], location: str) -> list[Finding]:
    findings: list[Finding] = []
    for index, left in enumerate(frames):
        for right in frames[index + 1 :]:
            if _overlaps(left, right):
                findings.append(
                    Finding(
                        check_id="LAYOUT-COLLISION",
                        status="fail",
                        category="layout",
                        location=location,
                        message=f"Text frames '{left['name']}' and '{right['name']}' overlap.",
                        fix="Separate the frames so each message has its own box.",
                    )
                )
    return findings


def _overlaps(left: dict[str, object], right: dict[str, object]) -> bool:
    ax1, ay1 = int(left["left"]), int(left["top"])
    ax2, ay2 = ax1 + int(left["width"]), ay1 + int(left["height"])
    bx1, by1 = int(right["left"]), int(right["top"])
    bx2, by2 = bx1 + int(right["width"]), by1 + int(right["height"])
    overlap_w = min(ax2, bx2) - max(ax1, bx1)
    overlap_h = min(ay2, by2) - max(ay1, by1)
    return overlap_w > _OVERLAP and overlap_h > _OVERLAP


def _pptx_source(frames: list[dict[str, object]], slide_height: int, location: str) -> list[Finding]:
    """When linting a pptx on its own, a slide with numbers needs a Source footer."""
    body = []
    footer = []
    for frame in frames:
        if int(frame["top"]) > slide_height * 0.88:
            footer.append(str(frame["text"]))
        else:
            body.append(str(frame["text"]))
    from deckcheck.structure import quantities

    found = []
    for text in body:
        found.extend(quantities(text))
    if not found:
        return []
    joined = " ".join(footer).casefold()
    if "source:" in joined and "none stated" not in joined:
        return [
            Finding(
                check_id="NUM-SOURCE",
                status="pass",
                category="structure",
                location=location,
                message="Rendered slide with numbers has a source footer.",
            )
        ]
    return [
        Finding(
            check_id="NUM-SOURCE",
            status="fail",
            category="structure",
            location=location,
            message="Rendered slide has numbers and no source footer.",
            fix="Add a footer that starts with 'Source:'.",
            evidence=", ".join(found[:4]),
        )
    ]
