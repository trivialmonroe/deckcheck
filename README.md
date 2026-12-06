# Deckcheck

Deckcheck builds an editable PowerPoint from a typed deck spec, then checks the prose, the storyline, the geometry, and the numbers. Deterministic Python does the rendering and the checks. An LLM is optional, and only for drafting sentences. The library runs with no API key.

It is aimed at a corporate planning team (an associate director and the people who write the readout). The worked example is a **fictional** telecom case, Northline Communications. The example is fictional and not any real carrier's data.

![Sample slide: cost-to-serve versus the benchmark band](docs/sample-slide.png)

## Quickstart

```bash
pip install -e ".[dev]"
deckcheck build examples/telecom/spec.yaml --out-dir examples/telecom/out
```

That writes:

- `examples/telecom/out/northline-fiber-densification.pptx`
- `examples/telecom/out/report.md` — passes, warnings, and failures
- `examples/telecom/out/report.json` — same content when you pass `--full`

The example is supposed to fail. Latest run: **status fail, prose score 25/100, 117 pass / 17 warn / 27 fail**. The failures are planted (a cost-to-serve figure outside its band, a bridge that does not add, a killer assumption at 0.35 confidence, a slop slide, and others). Clean slides in the same deck pass.

Agents should not read the whole report. This prints failures and warnings only, plus the counts:

```bash
deckcheck build examples/telecom/spec.yaml --out-dir /tmp/deck --json
```

`examples/telecom/out/report.failures.json` is that shape. Exit codes: `0` no failures, `1` at least one failure, `2` the spec did not parse.

Other commands:

```bash
deckcheck lint spec.yaml --json
deckcheck lint deck.pptx --json
deckcheck validate spec.yaml --json
deckcheck benchmarks import benchmarks.yaml --db benchmarks.sqlite
deckcheck benchmarks add --db benchmarks.sqlite --metric cost_to_serve --unit USD/line/month \
  --low 22 --typical 32 --high 40 --segment consumer --source "Public composite" --date 2025-06-01
deckcheck benchmarks list --db benchmarks.sqlite --json
deckcheck benchmarks ingest prior.yaml --db benchmarks.sqlite --label "FY25 plan"
deckcheck refresh examples/telecom/spec.yaml --out-dir /tmp/deck
deckcheck draft "peer cost to serve is $18 per line below our run-rate"
deckcheck spec schema
python -m deckcheck.mcp_server
```

`--fix` on `lint` rewrites deterministic prose in place (`utilize` becomes `use`, `in order to` becomes `to`). `build --fix` writes a sibling `spec.fixed.yaml` and renders that text. Passive voice and vague quantifiers are reported and not rewritten.

## Python API

```python
from deckcheck import build, draft_action_title, load_spec

result = build("spec.yaml", out_dir="out")
print(result.report.status, result.report.prose_score)
for finding in result.findings:
    if finding.status == "fail":
        print(finding.check_id, finding.location, finding.message)

# Offline. Pass an object with complete(prompt, purpose=...) if you want a model.
print(draft_action_title(["peer gap is $18 per line"], audience="network planning"))
```

`LLMClient` is a protocol. `build`, `lint`, and `validate` never call it.

## Architecture

```mermaid
flowchart LR
  spec["Deck spec YAML or JSON"] --> schema["Pydantic spec"]
  schema --> prose["Prose lint"]
  schema --> render["python-pptx render"]
  render --> pptx["Editable pptx"]
  render --> layout["Layout lint"]
  schema --> analysis["Analysis validation"]
  benches[("SQLite benchmarks and prior facts")] --> analysis
  prose --> report["Markdown and JSON report"]
  layout --> report
  analysis --> report
```

| Piece | What it does |
| --- | --- |
| Spec | Action title, body, chart or table, sources, and links to the metrics and assumptions the slide uses. |
| Render | Widescreen consulting layout: action title, one exhibit, source footer, executive summary, appendix. A corporate `.pptx` supplies page size and slide master. |
| Prose | Our lexicon, plus wrapped slop-guard, proselint, and textstat. Score is 0–100. |
| Structure | Titles tell the story, one message per slide, section overlap, density, numbers have sources. |
| Layout | Off-slide frames, estimated overflow, colliding text, minimum type size. |
| Analysis | Benchmark bands with pint conversion, prior-analysis drift, bridge and percent reconciliation, WWHTBT ledger, break-even, one-way tornado, seeded Monte Carlo, pandera tables. |
| Sources | Excel, CSV, and SQL bindings. Validate re-reads them and fails on a mismatch or a stale fingerprint. |
| Decision | Ask, decision, owner, date, a summary that leads with the recommendation, and a measurable outcome on every recommendation. |
| Pre-mortem | Top WWHTBT risks, rendered as an appendix slide, with a failure when a high-risk condition is still uncited. |
| Charts | Chart-type fit, title-versus-data, sort, zero baseline, labels, and a highlight on the bar the title is about. |

Speaker notes record the metric ids, evidence tags, and ledger ids for the slide.

## Deck spec

A slide is one message. The action title is a full sentence. `relies_on` points at metric and assumption ids. Claims point at evidence tags and WWHTBT conditions. A constant with no source or no known evidence tag fails the run.

```yaml
meta:
  title: Northline fiber densification
  date: "2026-03-01"
  template: template.pptx   # optional corporate pptx
storyline:
  governing_thought: Fiber densification pays back only if take-up clears 30 percent.
  sections:
    - id: situation
      title: The cost gap
      intent: Explain the cost gap versus peers
metrics:
  - id: cts
    name: Cost to serve
    value: 46
    unit: USD/line/month
    segment: consumer
    source: Northline cost study FY25 (fictional)
    evidence_tag: EV-CTS
    benchmark_key: cost_to_serve
    require_benchmark: true
slides:
  - id: s-gap
    layout: bullets          # title, section, summary, bullets, chart, table, two_column, appendix
    section: situation
    action_title: Peer cost to serve is $18 per line below our run-rate.
    bullets:
      - text: Our fully loaded cost to serve is $46 per line per month.
        metric_refs: [cts]
    sources:
      - label: Northline cost study FY25 (fictional)
        date: "2025-11-01"
    relies_on:
      metrics: [cts]
    claims:
      - id: c-gap
        text: The peer gap is $18 per line per month.
        evidence_tags: [EV-CTS]
        ledger_ids: [cond-cts]
```

`deckcheck spec schema` prints the JSON schema. Extra fields are rejected, so a typo fails at load time rather than slipping into the pptx.

Layouts: `title`, `section`, `summary`, `bullets`, `chart` (`column`, `bar`, `line`, `pie`, `waterfall`), `table`, `two_column`, `appendix`. Charts other than the waterfall are native Excel charts. The waterfall is drawn as shapes so the steps can float; the bridge check still compares those numbers to the spec.

## How to add a prose rule

Edit `src/deckcheck/data/lexicon.yaml`, or point `meta.lexicon` at a YAML file. A file you pass replaces the categories it includes and leaves the others in place.

```yaml
llm_isms:
  - pattern: '\bfnord\b'
    message: Do not say fnord.
    replacement: null
    autofix: false
    severity: fail
limits:
  max_bullet_words: 18
```

Categories: `llm_isms`, `fillers`, `hedges`, `buzzwords`, `vague_quantifiers`, `passive_participles`, `limits`. Patterns are case-insensitive. Autofix runs only when `autofix: true` and `replacement` is set (use `""` to delete the phrase).

To add a Python check, return `Finding` objects (`check_id`, `status`, `category`, `message`, `location`, `fix`). Prose wrappers for third-party tools live in `deckcheck.wrappers` and are the pattern to copy: import the library, map its result onto `Finding`, and if the import fails emit one warning instead of crashing the run.

## How to add a benchmark

```yaml
benchmarks:
  - metric: cost_to_serve
    unit: USD/line/month
    low: 22
    typical: 32
    high: 40
    segment: consumer
    period: FY25-FY26
    source: Fictional composite of published access-cost ranges
    date_captured: "2025-06-01"
```

```bash
deckcheck benchmarks import benchmarks.yaml --db benchmarks.sqlite
```

Import upserts on metric, unit, segment, period, and source. A deck can also set `benchmarks_file:` and `validate` will load it.

On a metric, `require_benchmark: true` warns when no row matches. `benchmark_key` selects the row; otherwise the metric id is used. Segment must match when both sides set one. The newest row captured on or before the deck date is the one that is used. `validation.stale_after_days` (default 548) warns when the band is older than that. Units convert through pint, including `$` to `USD`, `fraction` to `percent`, and per-month to per-year. The example stores ARPU as USD per line per year and states it per month; 62 per month is 744 per year and sits inside 576–936.

Prior decks are ingested with `deckcheck benchmarks ingest prior.yaml --db ... --label "FY25 plan"`, or listed under `prior_specs:` so `validate` loads them. The latest fact with the same id and segment is the comparison. Drift above `validation.prior_relative_tolerance` (default 5%) fails.

## WWHTBT, bridges, and tables

Each ledger condition has a statement, a load-bearing flag, a confidence from 0 to 1, an evidence tag, a test, and a killer flag. A killer condition under 0.50 confidence fails. A load-bearing condition that no slide cites fails. A claim with no evidence tag or no ledger id fails. That is the same rule as an uncited constant failing CI: every number carries a tag, or the run fails.

```yaml
model:
  outcome: annual_contribution
  formula: homes_passed * takeup * (arpu - cts) * 12
  capex: 420000000
  solve_for: takeup
  target: 70000000          # minimum acceptable outcome
  payback_fail_years: 6
  monte_carlo_n: 2000
  seed: 0
  inputs:
    takeup: {value: 0.28, unit: fraction, low: 0.18, high: 0.36}
```

The formula evaluator allows arithmetic and `min`, `max`, `abs`. It rejects attribute access and other calls, so a spec cannot shell out. One-way swings are ranked into a tornado. Monte Carlo draws a seeded triangular (or clamped normal) distribution. `target` is a minimum: if the base outcome is below it, the run fails and the report includes the break-even value of `solve_for`.

Bridges must satisfy `start + sum(deltas) ≈ end` within `tolerance`. If the slide is a waterfall, its series must match the bridge. Percent groups must sum to `expected_total`.

## Numbers tied to a source

```yaml
data_sources:
  - id: src_cts
    kind: excel          # excel, csv, or sql
    path: data/model.xlsx
    ref: CostToServe     # cell Sheet!C4 or a defined name
  - id: src_peer
    kind: csv
    path: data/actuals.csv
    column: value
    match: {metric: peer_cts}
  - id: src_homes
    kind: sql
    url: sqlite:///data/facts.sqlite
    query: "SELECT homes FROM footprint WHERE year = 2026"
metrics:
  - id: cts
    value: 46
    binding:
      source: src_cts
      tolerance: 0.05
      snapshot:          # written by build or refresh
        value: 46
        fingerprint: sha256:…
        captured_at: "2026-03-01T00:00:00+00:00"
```

A bullet, a chart point (`series.bindings`), a table cell (`{value: 45, binding: {source: …}}`), or a title (`title_binding`) can carry the same binding. `deckcheck validate` re-reads the file or query. `SOURCE-MISMATCH` fails when the live value moved. `SOURCE-STALE` fails when the fingerprint changed even if the value did not. `SOURCE-COVERAGE` reports how many displayed numbers are bound. A slide with `require_bindings: true` fails `SOURCE-UNBOUND` for each unbound number.

SQL bindings accept a single `SELECT`. `deckcheck refresh` writes the live values back into the spec (a sibling `spec.refreshed.yaml`, or the spec itself with `--in-place`), updates fingerprints, re-renders, and lists what changed as `SOURCE-REFRESH`.

## So-what

```yaml
decision:
  ask: Approve a 12-month pilot and hold the full build.
  needed: Go or no-go on the pilot.
  owner: Associate director, network planning
  deadline: "2026-03-15"
  recommendation: The plan misses a six-year payback unless take-up rises above 30 percent.
  llm_judge: false
```

`DEC-ASK`, `DEC-NEEDED`, `DEC-OWNER`, and `DEC-DEADLINE` fail when the field is empty and the prose does not imply it. `DEC-LEAD` fails when the executive-summary title is not that recommendation. A recommendation slide (role `recommendation`, or a title that says "approve" or "we should") must name a number and a time (`DEC-OUTCOME`). A slide titled like an overview, or marked `role: interesting`, fails `DEC-IMPLICATION` when it never says what to do. Set `llm_judge: true` and pass a `DecisionJudge` to `build` or `validate` for borderline slides. With no judge, the heuristic stands and `DEC-JUDGE` warns.

## Pre-mortem

Conditions are scored `(1 - confidence) × load`, with extra weight for a killer flag and for tornado swing on `input_key`. The top three become an appendix table (`premortem.auto`, on by default) with columns Risk, Confidence, Impact, and Test. Risk uses `short_label` when that field is a complete sentence, otherwise the full statement. Nothing is clipped to a word cap. A long row wraps, and a long list splits across slides. `PROSE-FRAGMENT` fails a bullet or table cell that ends mid-sentence or on an ellipsis. `PREMORTEM-GAP` fails when a killer, or any top-three risk, is still not cited by a claim.

## Charts that make the point

A change or a bridge wants a waterfall. A ranking wants a sorted bar. A trend wants a line. A part-to-whole wants a bar, and a pie past four slices fails `CHART-TYPE`. `CHART-CONSISTENCY` checks that numbers and words such as above, below, and largest agree with the series. `CHART-SORT` fails an unsorted ranking. `CHART-AXIS` fails a bar or column whose `axis_min` is not zero; the renderer starts at zero unless you set `axis_min`. `CHART-LABEL` requires a unit, category names, and series names. On a column, bar, or pie, the bar matching the first number in the action title stays navy and the rest are muted.

Input CSVs use a small schema in the spec, checked with pandera:

```yaml
table_schemas:
  build_costs:
    columns:
      takeup: {type: float, min: 0, max: 1}
data_tables:
  - id: builds
    path: data/builds.csv
    schema: build_costs
```

## Team usage

1. Write the governing thought and the action titles before any chart. `deckcheck lint` on the spec is the ghost-deck test: the titles alone should tell the story.
2. Put every number in `metrics` or `assumptions` with a source and an evidence tag. Then point the slide at those ids.
3. Import the benchmark file the team maintains. Refresh any band older than the stale window before the meeting, or leave the warning on the slide.
4. Ingest the last readout as a prior. If a metric moved, the action title should say so. The checker will fail the silent change.
5. Write the WWHTBT ledger for anything load-bearing. Killer conditions need a test and a confidence you can defend.
6. `deckcheck build spec.yaml --json`. Fix failures. Do not paste the pptx back into a model; the JSON failures are the whole review.
7. Optional: draft a title from the facts with your own `LLMClient`, then lint it. The offline drafter only restates the first fact.
8. The associate director reads the pptx. The appendix holds the tornado, the mix that does reconcile, and the methods.

## Worked example

`examples/telecom/spec.yaml` is the Northline fiber case. Template: `examples/telecom/template.pptx`. Planted problems, and the checks that catch them:

| Planted problem | Check |
| --- | --- |
| Cost to serve $46 versus a $22–$40 band | `BENCH-RANGE` fail. Peer at $28 passes. |
| ARPU stated per month, benchmark stored per year | `BENCH-RANGE` pass after pint conversion |
| Churn band captured 2022-01-01 | `BENCH-STALE` warn, and the value is inside the band |
| No WACC benchmark | `BENCH-MISSING` warn |
| Cost to serve was $41 in the FY25 plan | `PRIOR-DRIFT` fail. ARPU $61 to $62 passes. |
| Bridge 46 − 6 − 8 − 4 stated as 26 (it is 28) | `BRIDGE-SUM` fail. The chart matches the stated bridge, so `BRIDGE-CHART` passes. |
| Headcount 100 − 20 − 30 = 50 | `BRIDGE-SUM` pass |
| Mix 45 + 30 + 20 | `PCT-SUM` fail. The 50 + 30 + 20 mix passes. |
| Slide of LLM-isms, a vague "significant", passive "are expected", a 23-word bullet | `PROSE-LLM`, `PROSE-VAGUE`, `PROSE-PASSIVE`, `PROSE-LENGTH`, `PROSE-SLOP`, `PROSE-PROSELINT` |
| Title "Market overview" | `STRUCT-TITLE` fail. Sentence titles pass. |
| Two sentences in one title, and $12 million with no source or evidence | `STRUCT-ONE`, `NUM-SOURCE`, `CLAIM-COVERAGE` |
| Killer take-up confidence 0.35 | `WWHTBT-KILLER` fail |
| Wholesale-rates condition cited by no slide | `LEDGER-ORPHAN` fail |
| Base contribution $64.5 million versus a $70 million hurdle; payback 6.51 years | `WWHTBT-BASE` and `PAYBACK` fail. Tornado's largest swing is cost to serve. |
| `data/builds.csv` has take-up 1.4 | `TABLE-SCHEMA` fail. `data/pilot.csv` passes. |
| Cost to serve bound to `CostToServe` in `data/model.xlsx` | `SOURCE-MATCH` pass. Peer CSV reads 30 against a slide value of 28: `SOURCE-MISMATCH`. Capex per home fingerprint is stale: `SOURCE-STALE`. The $12 million upside has `require_bindings` and no binding: `SOURCE-UNBOUND`. |
| Decision block filled; summary title is the recommendation | `DEC-ASK`, `DEC-LEAD` pass. "We should expand the footprint" has no target or date: `DEC-OUTCOME` fail. "Market overview" has no implication: `DEC-IMPLICATION` fail. |
| Pre-mortem auto slide cites the top three risks | `PREMORTEM-SLIDE` pass. Franchise approval is a killer outside that top three and is uncited: `PREMORTEM-GAP` fail. |
| Six-slice pie, unsorted ranking, title that says peer is above Northline, axis starting at 20 | `CHART-TYPE`, `CHART-SORT`, `CHART-CONSISTENCY`, `CHART-AXIS` fail. The cost-to-serve column chart passes and highlights $46. |
| Section intents that repeat each other | `STRUCT-MECE` warn |
| `examples/telecom/bad_layout.pptx` | `deckcheck lint` reports overflow, collision, off-slide text, and 8 pt type. The generated deck itself passes `LAYOUT-OK`. |

Full report: [examples/telecom/out/report.md](examples/telecom/out/report.md). Failures only: [examples/telecom/out/report.failures.json](examples/telecom/out/report.failures.json). Layout fixture report: [examples/telecom/out/layout-report.md](examples/telecom/out/layout-report.md).

![Pre-mortem slide](docs/premortem-slide.png)

![Summary slide](docs/summary-slide.png)

## MCP and the agent skill

```bash
python -m deckcheck.mcp_server
```

Tools: `deckcheck_lint`, `deckcheck_validate`, `deckcheck_build`, `deckcheck_benchmarks_list`, `deckcheck_spec_schema`. Results are the failures-only JSON.

`skills/deckcheck/SKILL.md` tells an assistant to run the CLI and read the failures instead of the deck.

## What we reuse, and what we built

Dependencies, not vendored copies. Licenses checked against the upstream license files and PyPI metadata.

| Library | Use | License |
| --- | --- | --- |
| [python-pptx](https://github.com/scanny/python-pptx) | Editable pptx read and write | MIT |
| [pydantic](https://github.com/pydantic/pydantic) | Deck spec | MIT |
| [PyYAML](https://github.com/yaml/pyyaml) | YAML specs and benchmarks | MIT |
| [pint](https://github.com/hgrecco/pint) | Unit conversion. GitHub's API reports no SPDX field; the license file is BSD-3-Clause, and PyPI says the same. | BSD-3-Clause |
| [pandera](https://github.com/unionai-oss/pandera) | CSV schema checks | MIT |
| pandas | Data frames for pandera | BSD-3-Clause |
| [textstat](https://github.com/textstat/textstat) | Flesch-Kincaid grade and reading ease, behind `Finding` | MIT |
| [proselint](https://github.com/amperser/proselint) 0.16 | Prose checks, behind `Finding`. PyPI license text is the BSD-3-Clause terms. | BSD-3-Clause |
| [slop-guard](https://github.com/eric-tramel/slop-guard) 0.5 | `analyze_text` score and violations, behind `Finding` | MIT |
| [openpyxl](https://foss.heptapod.net/openpyxl/openpyxl) | Read Excel cells and named ranges for source bindings | MIT |
| [SQLAlchemy](https://www.sqlalchemy.org/) | Run a single SELECT for a SQL binding, including sqlite URLs | MIT |

Not used as dependencies, and why:

- **scale-venture-partners/overset** (MIT). It measures rendered pixels through LibreOffice and poppler, and the project is marked alpha. We reimplemented off-slide, overflow, collision, and minimum type size from the pptx geometry so CI does not need LibreOffice. The ideas are overset's; the code is not.
- **scale-venture-partners/riff** (MIT, package `riff-lint`). The useful judgment rules call TypeSafe's Jev model, which needs a network and tokens. That breaks the offline requirement. Static overlap with slop-guard and proselint did not justify the dependency.
- **jman4162/capex-atlas** (Apache-2.0). We borrowed the design idea that an uncited constant fails the run. No code is copied.
- **rethinkpriorities/squigglepy** and **SALib** (both MIT). A seeded triangular Monte Carlo and a one-way tornado cover this deck. Those libraries are the right tool for a fuller uncertainty stack, and they are easy to add later behind the same results dict.
- **errata-ai/vale** (MIT) and **md2pptx** (MIT). Vale is a Go binary; our YAML lexicon is the customization point. md2pptx converts markdown, which is a different authoring model than a typed spec.
- **consulting-deck** and **modelforge** have no detectable SPDX license in the survey metadata, so nothing was copied. Slide layout is our own.

Our lexicon and the structure, benchmark, bridge, and WWHTBT checks are original. Third-party tools are wrapped in `deckcheck.wrappers` and `deckcheck.tables`; their sources are not in this repo.

## Tests

```bash
pytest
ruff check src tests
```

CI runs both on Python 3.11 and 3.12 and requires coverage of at least 80%. The suite covers the spec, render (including a corporate template's page size), prose autofix and a custom lexicon, structure, the broken-layout fixture, benchmarks, pint conversion, priors, bridges, sensitivity, pandera, the CLI's failures-only JSON, and the MCP framing. `tests/test_example.py` builds the Northline deck and asserts the planted failures and the passing counterparts.

## Known gaps

- Overflow is estimated from font size and frame size. It is not a LibreOffice render, so a font the renderer substitutes can still clip. `bad_layout.pptx` shows the check firing; it will not catch every PowerPoint-only wrapping quirk.
- The verb test for action titles is a word list. "Market overview" fails. A sentence that uses an unusual verb not in the list can fail too.
- Section overlap is token Jaccard on the section intents, not a reader's judgment of MECE.
- Passive voice matches a participle list (`is expected`, `are required`). It misses other passive constructions and it does not rewrite them.
- Waterfall bars are shapes, not an embedded chart, so an analyst cannot edit them as Excel data. The numbers still have to match the bridge.
- Monte Carlo is one-way uncertainty (triangular or clamped normal), not a correlated model and not Sobol. The seed is fixed so a rerun matches.
- Benchmarks match on metric key and segment. They do not know that "FY26" and "2026" are the same period beyond the strings you store.
- The prose score blends our penalties with slop-guard's score. One sloppy slide pulls the deck score down, which is what the example shows (25/100). Per-slide `PROSE-SLOP` rows are the way to see which slide did it.
