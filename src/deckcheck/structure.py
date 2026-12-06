"""Storyline checks: pyramid titles, one message, MECE-ish sections, density, sources.

The verb list is a heuristic, not a parser. It is good enough to reject topic
labels such as "Market overview" and to accept a sentence with a real verb.
"""

from __future__ import annotations

import re

from deckcheck.models import Finding
from deckcheck.prose import word_count
from deckcheck.spec import DeckSpec, SlideSpec, cell_plain

_VERBS = frozenset(
    """
    is are was were be been being has have had will can could should must may might
    do does did pay pays paid close closes closed return returns cut cuts reduce reduces
    reduced grow grows grown miss misses missed require requires required stay stays stayed
    hold holds held fund funds funded add adds added reach reaches reached clear clears
    cleared widen widens narrowed narrow narrows exceed exceeds fall falls fell rise rises
    rose save saves saved cost costs deliver delivers remain remains trail trails lead leads
    beat beats lag lags need needs take takes took make makes made open opens keep keeps
    leave leaves left bring brings push pushes pull pulls show shows put puts set sets
    run runs ran turn turns move moves moved cover covers earn earns spend spends spent
    invest invests recover recovers improve improves worsen worsens create creates hit hits
    generate generates produce produces support supports depend depends assume assumes
    imply implies mean means suggest suggests indicate indicates demand demands offer offers
    carry carries face faces sit sits stand stands look looks come comes go goes went
    approve approves reject rejects defer defers proceed proceeds build builds buy buys
    sell sells launch launches delay delays shift shifts freeze freezes stop stops start
    starts raise raises lower lowers expand expands shrink shrinks target targets retire
    retires migrate migrates densify densifies harvest harvests reallocate reallocates
    prioritize prioritizes outpace outpaces land lands sum sums drive drives driven change
    changes changed increase increases decrease decreases fail fails pass passes break breaks
    justify justifies erode erodes compress compresses restore restores capture captures
    leverage leverages unlock unlocks empower empowers delve delves utilize utilizes
    showcase showcases foster fosters sit sits sum sums
    lose loses lost win wins choose chooses select selects recommend recommends avoid avoids
    limit limits accept accepts collect collects charge charges price prices bill bills
    miss misses sit sits
    """.split()
)

_STOP = frozenset(
    """
    a an the of to and or for in on with our we is are that this by from as at into over
    than its be it their they was were be been being has have had will can
    """.split()
)

_QUANTITY = re.compile(
    r"""(?ix)
    (?:
        [$€£]\s*\d[\d,]*(?:\.\d+)?(?:\s*(?:million|billion|thousand|bn|mm))?
        |
        \d[\d,]*(?:\.\d+)?\s*(?:%|percent|percentage\s+points|pp|bps)
        |
        \d[\d,]*(?:\.\d+)?\s*(?:million|billion|thousand|bn)
        |
        \d[\d,]*(?:\.\d+)?\s*(?:gbps|mbps|tbps|ghz|mhz)
        |
        \d[\d,]*(?:\.\d+)?\s*(?:years?|months?|days?|lines?|homes?|subscribers?)
        |
        \d[\d,]*(?:\.\d+)?\s*(?:per|/)\s*[A-Za-z]+
        |
        \d{1,3}(?:,\d{3})+(?:\.\d+)?
        |
        \d+\.\d+
    )
    """
)
_SENTENCE_END = re.compile(r"(?<!\d)[.!?](?!\d)|;")
_TOKEN = re.compile(r"[a-z0-9]+")

_EXEMPT_LAYOUTS = frozenset({"title", "section"})


def has_verb(text: str) -> bool:
    tokens = _TOKEN.findall(text.casefold())
    return any(token in _VERBS for token in tokens)


def sentence_markers(text: str) -> int:
    return len(_SENTENCE_END.findall(text))


def quantities(text: str) -> list[str]:
    return [match.group(0).strip() for match in _QUANTITY.finditer(text)]


def lint_structure(spec: DeckSpec) -> list[Finding]:
    findings: list[Finding] = []
    findings.extend(_governing(spec))
    findings.extend(_sections(spec))
    findings.extend(_mece(spec))
    findings.extend(_summary(spec))
    findings.extend(_order(spec))
    for slide in spec.slides:
        findings.extend(_title(slide))
        findings.extend(_one_message(slide))
        findings.extend(_density(spec, slide))
        findings.extend(_sources(slide))
    return findings


def _governing(spec: DeckSpec) -> list[Finding]:
    text = spec.storyline.governing_thought.strip()
    if has_verb(text) and word_count(text) >= 8:
        return [
            Finding(
                check_id="STRUCT-GOVERNING",
                status="pass",
                category="structure",
                location="storyline",
                message="The governing thought is a sentence.",
            )
        ]
    return [
        Finding(
            check_id="STRUCT-GOVERNING",
            status="fail",
            category="structure",
            location="storyline",
            message="The governing thought must be a full sentence of at least eight words.",
            fix="State the decision and the condition that makes it true.",
        )
    ]


def _title(slide: SlideSpec) -> list[Finding]:
    if not slide.narrative or slide.layout in _EXEMPT_LAYOUTS:
        return []
    if has_verb(slide.action_title):
        return [
            Finding(
                check_id="STRUCT-TITLE",
                status="pass",
                category="structure",
                location=slide.id,
                message="Action title has a verb, so it can carry the storyline.",
            )
        ]
    return [
        Finding(
            check_id="STRUCT-TITLE",
            status="fail",
            category="structure",
            location=slide.id,
            message=f"Title reads as a topic label: '{slide.action_title}'.",
            fix="Rewrite it as one sentence with a verb that states the takeaway.",
        )
    ]


def _one_message(slide: SlideSpec) -> list[Finding]:
    if not slide.narrative or slide.layout in _EXEMPT_LAYOUTS:
        return []
    markers = sentence_markers(slide.action_title)
    if markers > 1:
        return [
            Finding(
                check_id="STRUCT-ONE",
                status="fail",
                category="structure",
                location=slide.id,
                message="The title carries more than one sentence. Split the slide.",
                fix="Keep one takeaway in the title and move the second to its own slide.",
                evidence=slide.action_title,
            )
        ]
    return [
        Finding(
            check_id="STRUCT-ONE",
            status="pass",
            category="structure",
            location=slide.id,
            message="Title states one message.",
        )
    ]


def _density(spec: DeckSpec, slide: SlideSpec) -> list[Finding]:
    parts = [slide.action_title]
    if slide.subtitle:
        parts.append(slide.subtitle)
    parts.extend(bullet.text for bullet in slide.bullets)
    if slide.chart:
        parts.extend(slide.chart.categories)
        parts.extend(series.name for series in slide.chart.series)
    if slide.table:
        parts.extend(slide.table.columns)
        for row in slide.table.rows:
            parts.extend("" if cell_plain(cell) is None else str(cell_plain(cell)) for cell in row)
    count = word_count(" ".join(parts))
    bullets = len(slide.bullets)
    style = spec.style
    status = "pass"
    notes: list[str] = []
    if count > style.max_slide_words or bullets > style.hard_max_bullets:
        status = "fail"
    elif count > style.warn_slide_words or bullets > style.max_bullets:
        status = "warn"
    if count > style.warn_slide_words:
        notes.append(f"{count} words")
    if bullets > style.max_bullets:
        notes.append(f"{bullets} bullets")
    message = "Text density is in range."
    if notes:
        message = "Slide is heavy: " + ", ".join(notes) + "."
    return [
        Finding(
            check_id="STRUCT-DENSITY",
            status=status,
            category="structure",
            location=slide.id,
            message=message,
            fix="Move detail to the appendix and keep one exhibit on the slide." if status != "pass" else "",
            evidence=f"words={count} bullets={bullets}",
        )
    ]


def _sources(slide: SlideSpec) -> list[Finding]:
    found = slide_quantities(slide)
    if not found:
        return []
    preview = ", ".join(found[:6])
    if slide.sources:
        return [
            Finding(
                check_id="NUM-SOURCE",
                status="pass",
                category="structure",
                location=slide.id,
                message="Quantified slide has a source footer.",
                evidence=preview,
            )
        ]
    return [
        Finding(
            check_id="NUM-SOURCE",
            status="fail",
            category="structure",
            location=slide.id,
            message="Numbers on the slide have no source.",
            fix="Add a source with a label and a date.",
            evidence=preview,
        )
    ]


def slide_quantities(slide: SlideSpec) -> list[str]:
    texts = [slide.action_title, slide.subtitle or ""]
    texts.extend(bullet.text for bullet in slide.bullets)
    found: list[str] = []
    for text in texts:
        found.extend(quantities(text))
    if slide.chart:
        found.append(f"chart ({slide.chart.kind})")
    if slide.table:
        for row in slide.table.rows:
            for cell in row:
                plain = cell_plain(cell)
                if isinstance(plain, bool):
                    continue
                if isinstance(plain, (int, float)):
                    found.append(str(plain))
                elif isinstance(plain, str):
                    found.extend(quantities(plain))
    return found


def _sections(spec: DeckSpec) -> list[Finding]:
    findings: list[Finding] = []
    used = {slide.section for slide in spec.slides if slide.section}
    for section in spec.storyline.sections:
        if section.id not in used:
            findings.append(
                Finding(
                    check_id="STRUCT-MECE",
                    status="fail",
                    category="structure",
                    location=section.id,
                    message=f"Section '{section.title}' has no slides.",
                    fix="Add the slides or drop the section.",
                )
            )
    for slide in spec.slides:
        if slide.layout in {"title"}:
            continue
        if not slide.section:
            findings.append(
                Finding(
                    check_id="STRUCT-SECTION",
                    status="fail",
                    category="structure",
                    location=slide.id,
                    message="Content slide is not in a section.",
                    fix="Set section to one of the storyline ids.",
                )
            )
    if not any(item.check_id == "STRUCT-SECTION" and item.status == "fail" for item in findings):
        findings.append(
            Finding(
                check_id="STRUCT-SECTION",
                status="pass",
                category="structure",
                location="storyline",
                message="Every content slide sits in a section.",
            )
        )
    return findings


def _mece(spec: DeckSpec) -> list[Finding]:
    findings: list[Finding] = []
    sections = spec.storyline.sections
    used = {slide.section for slide in spec.slides if slide.section}
    empty = any(section.id not in used for section in sections)
    flagged = False
    for index, left in enumerate(sections):
        left_tokens = _intent_tokens(left.intent)
        for right in sections[index + 1 :]:
            right_tokens = _intent_tokens(right.intent)
            if not left_tokens or not right_tokens:
                continue
            score = len(left_tokens & right_tokens) / len(left_tokens | right_tokens)
            if score >= spec.style.mece_jaccard_warn:
                flagged = True
                findings.append(
                    Finding(
                        check_id="STRUCT-MECE",
                        status="warn",
                        category="structure",
                        location=f"{left.id}/{right.id}",
                        message=(
                            f"Section intents overlap (Jaccard {score:.2f}). "
                            "Separate what each section is allowed to argue."
                        ),
                        evidence=f"'{left.intent}' vs '{right.intent}'",
                    )
                )
    if not flagged and not empty:
        findings.append(
            Finding(
                check_id="STRUCT-MECE",
                status="pass",
                category="structure",
                location="storyline",
                message="Section intents do not obviously overlap, and none are empty.",
            )
        )
    return findings


def _summary(spec: DeckSpec) -> list[Finding]:
    content = [slide for slide in spec.slides if slide.layout not in {"title", "section"}]
    summaries = [slide for slide in spec.slides if slide.layout == "summary"]
    if len(content) < 4:
        return []
    if summaries:
        return [
            Finding(
                check_id="STRUCT-SUMMARY",
                status="pass",
                category="structure",
                location=summaries[0].id,
                message="The deck opens the argument with an executive summary.",
            )
        ]
    return [
        Finding(
            check_id="STRUCT-SUMMARY",
            status="fail",
            category="structure",
            location="storyline",
            message="A deck of this length needs an executive summary slide.",
            fix="Add a layout: summary slide whose title is the governing thought.",
        )
    ]


def _order(spec: DeckSpec) -> list[Finding]:
    seen_appendix = False
    for slide in spec.slides:
        appendix = slide.layout == "appendix" or (slide.section or "").casefold() == "appendix"
        if appendix:
            seen_appendix = True
            continue
        if seen_appendix and slide.layout not in {"section"}:
            return [
                Finding(
                    check_id="STRUCT-ORDER",
                    status="fail",
                    category="structure",
                    location=slide.id,
                    message="A narrative slide appears after the appendix.",
                    fix="Move the appendix to the end.",
                )
            ]
    return [
        Finding(
            check_id="STRUCT-ORDER",
            status="pass",
            category="structure",
            location="storyline",
            message="Appendix material is at the end of the deck.",
        )
    ]


def _intent_tokens(text: str) -> set[str]:
    return {token for token in _TOKEN.findall(text.casefold()) if token not in _STOP and len(token) > 2}
