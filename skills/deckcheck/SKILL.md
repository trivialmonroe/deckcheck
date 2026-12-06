---
name: deckcheck
description: Build, lint, and validate an executive PowerPoint spec with deckcheck. Use when writing or reviewing a leadership deck, action titles, benchmarks, a WWHTBT ledger, or a pptx that must stay editable and sourced.
---

# Deckcheck

Deckcheck is a local, offline checker for executive analysis slides. Deterministic Python renders the pptx and runs the checks. Do not invent numbers, sources, or benchmark ranges. Read the machine-readable report and fix only what it flags.

## When to use it

- A deck spec (YAML or JSON) is being drafted or revised.
- A `.pptx` needs a geometry and source-footer check.
- A metric, bridge, percent mix, or assumption changed and should be reconciled with benchmarks and a prior analysis.
- An agent is about to spend tokens reading a whole deck. Run deckcheck first and read the failures.

## Commands

From the repo root, with the package installed:

```bash
deckcheck build spec.yaml --out-dir out --json
deckcheck lint spec.yaml --json
deckcheck lint deck.pptx --json
deckcheck validate spec.yaml --json
deckcheck benchmarks import benchmarks.yaml --db benchmarks.sqlite
deckcheck benchmarks list --db benchmarks.sqlite --json
deckcheck refresh spec.yaml --json
deckcheck spec schema
```

`--json` prints failures and warnings, plus pass/warn/fail counts. It omits passing rows. Add `--full` only when you need the passes. Exit code 0 means no failures. Exit code 1 means at least one failure. Exit code 2 means the spec did not parse.

The markdown report (`report.md`) always lists passes, warnings, and failures.

## What the agent should do

1. Load the spec. Do not paste confidential numbers into a prompt. The example in `examples/telecom/` is fictional.
2. Run `deckcheck build spec.yaml --json` and read stdout, not the pptx XML.
3. Fix failing checks in the spec. Deterministic prose fixes are available with `--fix` (fillers such as "in order to"). Do not autofix judgment calls such as passive voice; the report says so.
4. Rebuild until status is not `fail`, or until the remaining failures are intentional and explained in the action title.
5. Leave drafting to the optional LLM interface only when a human asked for prose. `deckcheck draft` itself is offline and only restates a fact as a sentence.

## Checks worth knowing

- `PROSE-*` — LLM-isms, filler, hedges, buzzwords, vague quantifiers, passive voice, bullet length, readability (textstat), slop-guard, proselint.
- `STRUCT-*` — action title has a verb, one message, section overlap, density, executive summary, appendix order.
- `NUM-SOURCE` — a number on a slide needs a source.
- `UNCITED-CONSTANT` / `CLAIM-COVERAGE` / `LEDGER-ORPHAN` — every constant and claim points at an evidence tag and a WWHTBT condition.
- `BENCH-RANGE` / `BENCH-STALE` — the number is outside, or the band is old. Units are converted with pint.
- `PRIOR-DRIFT` — the number moved versus the latest prior analysis.
- `BRIDGE-SUM` / `PCT-SUM` — a waterfall or a mix does not add up.
- `WWHTBT-KILLER` / `WWHTBT-BASE` / `PAYBACK` / `SENS-TORNADO` — the case depends on a weak killer assumption, or the base case misses the hurdle.
- `TABLE-SCHEMA` — a CSV failed its pandera schema.
- `LAYOUT-*` — off-slide text, estimated overflow, colliding frames, type below the minimum.
- `SOURCE-MATCH` / `SOURCE-MISMATCH` / `SOURCE-STALE` / `SOURCE-UNBOUND` / `SOURCE-COVERAGE` — a number is tied to Excel, CSV, or SQL. `deckcheck refresh` pulls the live value and re-renders.
- `DEC-ASK` / `DEC-NEEDED` / `DEC-OWNER` / `DEC-DEADLINE` / `DEC-LEAD` / `DEC-OUTCOME` / `DEC-IMPLICATION` — the so-what. The optional judge stays off unless `decision.llm_judge` is true and a judge is passed.
- `PREMORTEM-RANK` / `PREMORTEM-SLIDE` / `PREMORTEM-GAP` — top WWHTBT risks, the generated pre-mortem slide, and any high-risk condition still uncited.
- `CHART-TYPE` / `CHART-CONSISTENCY` / `CHART-SORT` / `CHART-AXIS` / `CHART-LABEL` — chart fit, title versus data, sort, a zero baseline, and labels. The renderer highlights the bar named by the first number in the title.

## Adding a rule or a benchmark

Prose rules live in `src/deckcheck/data/lexicon.yaml`. A deck can set `meta.lexicon` to a YAML file that replaces any category it includes.

Benchmarks are YAML imported into SQLite:

```yaml
benchmarks:
  - metric: cost_to_serve
    unit: USD/line/month
    low: 22
    typical: 32
    high: 40
    segment: consumer
    period: FY26
    source: Public composite, with a date
    date_captured: "2025-06-01"
```

A metric opts in with `require_benchmark: true` and an optional `benchmark_key`.

## MCP

`python -m deckcheck.mcp_server` speaks MCP over stdio. Tools: `deckcheck_lint`, `deckcheck_validate`, `deckcheck_build`, `deckcheck_benchmarks_list`, `deckcheck_spec_schema`. Tool results are the same failures-only JSON.
