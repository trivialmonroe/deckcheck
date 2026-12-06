# Deckcheck report — examples/telecom/bad_layout.pptx

Status: **FAIL**
Prose score: **100/100** (clean)

## Summary

| Status | Count |
| --- | ---: |
| pass | 3 |
| warn | 0 |
| fail | 4 |

## Failures

### LAYOUT-COLLISION `slide 1`

Text frames 'TextBox 2' and 'TextBox 3' overlap.

Fix: Separate the frames so each message has its own box.

### LAYOUT-FONT `slide 1`

Body text is 8 pt, below the 12 pt minimum.

Evidence: This sentence is far too long for a one-inch box and will spill out of the frame

Fix: Set the body font to at least 12 pt.

### LAYOUT-OFFSLIDE `slide 1`

Text frame 'TextBox 4' extends past the slide edge.

Evidence: This box is off the slide.

Fix: Move the frame inside the margins.

### LAYOUT-OVERFLOW `slide 1`

Text in 'TextBox 1' needs about 0.80 in and the frame is 0.25 in.

Evidence: This sentence is far too long for a one-inch box and will spill out of the frame

Fix: Shorten the copy or make the frame taller.

## Warnings

None.

## Passes

### PROSE-PROSELINT `bad_layout.pptx`

proselint found nothing in this text.

### PROSE-READABILITY `bad_layout.pptx`

Only 37 words; skipped the readability grade.

### PROSE-SLOP `bad_layout.pptx`

slop-guard score 100/100 (clean).

Evidence: words=37
