# Deckcheck report — examples/telecom/spec.yaml

Status: **FAIL**
Prose score: **25/100** (rewrite)

## Summary

| Status | Count |
| --- | ---: |
| pass | 117 |
| warn | 17 |
| fail | 27 |

## Failures

### BENCH-RANGE `cts`

Cost to serve is outside the benchmark band (46 USD/line/month vs 22–40).

Evidence: 46 USD/line/month = 46 USD/line/month; band 22 to 40 (typical 32); source: Fictional composite of published access-cost ranges; captured 2025-06-01

Fix: Explain the gap on the slide or correct the number.

### BRIDGE-SUM `s-bridge`

Bridge 'cts_bridge' does not reconcile: 46 + steps = 28, stated end is 26.

Evidence: USD/line/month

Fix: Correct the end point or one of the steps before the slide is shown.

### CLAIM-COVERAGE `s-two c-upside`

Claim 'Upside of $12 million' has no evidence tag and no ledger condition.

Fix: Attach an evidence tag from the catalog and a WWHTBT condition.

### LEDGER-ORPHAN `cond-orphan`

Load-bearing condition is not cited by any slide: Wholesale dark-fiber rates stay flat through FY27.

Fix: Put the condition on the slide that depends on it, or drop it from the ledger.

### NUM-SOURCE `s-two`

Numbers on the slide have no source.

Evidence: $12 million

Fix: Add a source with a label and a date.

### NUM-SOURCE `slide 11`

Rendered slide has numbers and no source footer.

Evidence: $12 million

Fix: Add a footer that starts with 'Source:'.

### PAYBACK `annual_contribution`

Payback at the base case is 6.51 years on capex 420.00 million.

Evidence: warn>4.0 fail>6.0

Fix: Lower capex or raise the annual contribution before this goes to the committee.

### PCT-SUM `s-mix`

'capex_mix' sums to 95 percent, not 100 (tolerance 0.1).

Fix: Find the missing slice or change the stated total.

### PRIOR-DRIFT `cts`

Cost to serve moved 12.2% from 'FY25 plan', past the 5.0% tolerance.

Evidence: now 46 USD/line/month; prior 41 USD/line/month (41 USD/line/month) in 'FY25 plan'

Fix: Call out the change in the action title, or restore the prior number.

### PROSE-BUZZ `s-slop title`

If you mean 'use', say 'use'. If you mean operating leverage, say that. Found 'leverage'.

Evidence: leverage

### PROSE-BUZZ `s-slop title`

Name the cost or revenue effect in units. Found 'synergies'.

Evidence: synergies

### PROSE-LENGTH `s-slop bullet 2`

Bullet is 23 words (warn over 16, fail over 22).

Fix: Cut it to one idea, or move the rest into the appendix.

### PROSE-LLM `s-slop bullet 1`

Delete the throat-clearing and start at the fact. Found 'It's important to note that'.

Evidence: It's important to note that

Fix: Delete this phrase.

### PROSE-LLM `s-slop bullet 1`

Name the decision the team can now make. Found 'empower'.

Evidence: empower

### PROSE-LLM `s-slop bullet 1`

Replace 'delve' with a plain verb such as 'examine' or 'review'. Found 'delve'.

Evidence: delve

Fix: Replace with 'examine'.

### PROSE-LLM `s-slop bullet 1`

Use 'use'. Found 'utilize'.

Evidence: utilize

Fix: Replace with 'use'.

### PROSE-LLM `s-slop title`

Name the parts instead of calling them holistic. Found 'holistic'.

Evidence: holistic

### PROSE-LLM `s-slop title`

Name the shift in one concrete noun. Found 'paradigm'.

Evidence: paradigm

### PROSE-LLM `s-slop title`

Name what actually joins, or delete the word. Found 'seamless'.

Evidence: seamless

### PROSE-LLM `s-slop title`

Say what changes: cost, revenue, time, or risk. Found 'unlock'.

Evidence: unlock

### PROSE-SLOP `deck`

slop-guard score 5/100 (saturated).

Evidence: words=354

Fix: Replace 'leverage' with the specific action, result, or evidence. Cut 'seamless' unless you can name the concrete property, metric, or consequence. Replace 'paradigm' with the concrete object, event, or claim.

### PROSE-SLOP `s-slop`

slop-guard score 0/100 (saturated).

Evidence: words=52

Fix: Replace 'leverage' with the specific action, result, or evidence. Cut 'seamless' unless you can name the concrete property, metric, or consequence. Replace 'paradigm' with the concrete object, event, or claim.

### STRUCT-ONE `s-two`

The title carries more than one sentence. Split the slide.

Evidence: Densify fiber in the top metros. Fund it from the copper harvest.

Fix: Keep one takeaway in the title and move the second to its own slide.

### STRUCT-TITLE `s-overview`

Title reads as a topic label: 'Market overview'.

Fix: Rewrite it as one sentence with a verb that states the takeaway.

### TABLE-SCHEMA `builds`

Row 3 column 'takeup' failed less_than_or_equal_to(1.0): 1.4.

Evidence: column=takeup check=less_than_or_equal_to(1.0)

Fix: Fix the cell or tighten the story so the table matches the schema.

### WWHTBT-BASE `takeup`

Base annual_contribution is 64.51 million, below the hurdle 70.00 million. Break-even takeup is 0.3038 versus the base 0.28.

Fix: Do not take the case at the base. Show the break-even on the slide.

### WWHTBT-KILLER `cond-takeup`

Killer condition confidence is 0.35. Below 0.5 the case should not go forward on this belief.

Evidence: Take-up reaches 28 percent of homes passed by month 24.

Fix: The three-metro trial shows at least 22 percent by month 12.

## Warnings

### BENCH-MISSING `wacc`

No benchmark is stored for 'wacc' in segment 'corporate'.

Fix: Import a range before this number is used in a decision.

### BENCH-STALE `churn`

Benchmark for 'churn' was captured 2022-01-01, 1520 days before 2026-03-01.

Evidence: Fictional churn band captured for a prior planning cycle

Fix: Refresh the range or label the slide as using an old band.

### PROSE-BUZZ `s-slop bullet 1`

'Robust' is hiding the standard: uptime, error rate, or sample size. Found 'robust'.

Evidence: robust

### PROSE-FILLER `s-slop bullet 1`

Use 'to'. Found 'in order to'.

Evidence: in order to

Fix: Replace with 'to'.

### PROSE-LENGTH `s-slop bullet 1`

Bullet is 20 words (warn over 16, fail over 22).

Fix: Cut it to one idea, or move the rest into the appendix.

### PROSE-PASSIVE `s-slop bullet 2`

Passive construction 'are expected'. Name the actor.

Evidence: are expected

Fix: This one is a judgment call; deckcheck does not rewrite it.

### PROSE-PROSELINT `s-slop`

proselint misc.greylist: Use of 'utilize'. Do you know anyone who needs to utilize the word utilize?

### PROSE-SLOP-HIT `deck`

slop-guard slop_word: 'delve'.

Evidence: ...ortant to note that we must delve into the landscape and uti...

### PROSE-SLOP-HIT `deck`

slop-guard slop_word: 'holistic'.

Evidence: ...amless paradigm to unlock holistic synergies.  It's importan...

### PROSE-SLOP-HIT `deck`

slop-guard slop_word: 'landscape'.

Evidence: ...at we must delve into the landscape and utilize robust solut...

### PROSE-SLOP-HIT `deck`

slop-guard slop_word: 'leverage'.

Evidence: ... 95 percent, not 100.  We leverage a seamless paradigm to un...

### PROSE-SLOP-HIT `deck`

slop-guard slop_word: 'paradigm'.

Evidence: ....  We leverage a seamless paradigm to unlock holistic synerg...

### PROSE-SLOP-HIT `deck`

slop-guard slop_word: 'robust'.

Evidence: ... the landscape and utilize robust solutions in order to empo...

### PROSE-SLOP-HIT `deck`

slop-guard slop_word: 'seamless'.

Evidence: ..., not 100.  We leverage a seamless paradigm to unlock holist...

### PROSE-SLOP-HIT `deck`

slop-guard slop_word: 'unlock'.

Evidence: ...age a seamless paradigm to unlock holistic synergies.  It's ...

### PROSE-VAGUE `s-slop bullet 2`

Replace 'significant' with the number and the unit.

Evidence: Savings are expected by the finance team and the upside is significant without a figure attached to this claim in the current draft.

Fix: Put the quantity and the unit in the same sentence.

### STRUCT-MECE `situation/complication`

Section intents overlap (Jaccard 0.71). Separate what each section is allowed to argue.

Evidence: 'Explain the cost gap versus peers' vs 'Explain the cost gap versus peers and why it persists'

## Passes

### BENCH-RANGE `arpu`

Blended ARPU is inside the benchmark band.

Evidence: 62 USD/line/month = 744 USD/line/year; band 576 to 936 (typical 756); source: Fictional composite of public ARPU disclosures, stored per year; captured 2025-06-01

### BENCH-RANGE `capex_per_home`

Capex per home passed is inside the benchmark band.

Evidence: 350 USD/home = 350 USD/home; band 250 to 650 (typical 400); source: Fictional build-cost band per home passed; captured 2025-11-01

### BENCH-RANGE `churn`

Monthly churn is inside the benchmark band.

Evidence: 1.1 percent/month = 1.1 percent/month; band 0.6 to 1.8 (typical 1); source: Fictional churn band captured for a prior planning cycle; captured 2022-01-01

### BENCH-RANGE `peer_cts`

Peer cost to serve is inside the benchmark band.

Evidence: 28 USD/line/month = 28 USD/line/month; band 22 to 40 (typical 32); source: Fictional composite of published access-cost ranges; captured 2025-06-01

### BENCH-RANGE `takeup`

Fiber take-up is inside the benchmark band.

Evidence: 0.28 fraction = 0.28 fraction; band 0.15 to 0.4 (typical 0.27); source: Fictional take-up band for overbuild fiber; captured 2025-06-01

### BRIDGE-CHART `s-bridge`

Waterfall on 's-bridge' matches bridge 'cts_bridge'.

### BRIDGE-SUM `headcount`

Bridge 'headcount' reconciles to 50 people.

### CLAIM-COVERAGE `s-ask c-ask`

Claim is tied to evidence and a ledger condition.

### CLAIM-COVERAGE `s-bridge c-bridge`

Claim is tied to evidence and a ledger condition.

### CLAIM-COVERAGE `s-chart c-band`

Claim is tied to evidence and a ledger condition.

### CLAIM-COVERAGE `s-gap c-gap`

Claim is tied to evidence and a ledger condition.

### CLAIM-COVERAGE `s-mix c-mix`

Claim is tied to evidence and a ledger condition.

### CLAIM-COVERAGE `s-mix-ok c-mix-ok`

Claim is tied to evidence and a ledger condition.

### CLAIM-COVERAGE `s-summary c-summary`

Claim is tied to evidence and a ledger condition.

### CLAIM-COVERAGE `s-tornado c-tornado`

Claim is tied to evidence and a ledger condition.

### LAYOUT-OK `northline-fiber-densification.pptx`

No off-slide text, overflow, collisions, or undersized type.

### LEDGER-ORPHAN `cond-arpu`

Load-bearing condition is cited by a slide.

### LEDGER-ORPHAN `cond-churn`

Load-bearing condition is cited by a slide.

### LEDGER-ORPHAN `cond-cts`

Load-bearing condition is cited by a slide.

### LEDGER-ORPHAN `cond-takeup`

Load-bearing condition is cited by a slide.

### MODEL-CAPEX `capex`

Model input 'capex' matches the cited metric.

### MODEL-EVAL `annual_contribution`

Base annual_contribution is 64.51 million.

Evidence: homes_passed * takeup * (arpu - cts) * 12

### MODEL-LINK `arpu`

Model input 'arpu' matches the cited metric.

### MODEL-LINK `cts`

Model input 'cts' matches the cited metric.

### MODEL-LINK `homes_passed`

Model input 'homes_passed' matches the cited metric.

### MODEL-LINK `takeup`

Model input 'takeup' matches the cited metric.

### NUM-SOURCE `s-ask`

Quantified slide has a source footer.

Evidence: 1.1 percent, $420 million

### NUM-SOURCE `s-bridge`

Quantified slide has a source footer.

Evidence: $26, chart (waterfall)

### NUM-SOURCE `s-chart`

Quantified slide has a source footer.

Evidence: $46, $22, $40, chart (column)

### NUM-SOURCE `s-gap`

Quantified slide has a source footer.

Evidence: $18, $46, $28, $22, $40

### NUM-SOURCE `s-mix`

Quantified slide has a source footer.

Evidence: 95 percent, 45, 30, 20

### NUM-SOURCE `s-mix-ok`

Quantified slide has a source footer.

Evidence: 100 percent, 50, 30, 20

### NUM-SOURCE `s-summary`

Quantified slide has a source footer.

Evidence: 30 percent, $64.5 million, $420 million, 30 percent, 28 percent

### NUM-SOURCE `s-tornado`

Quantified slide has a source footer.

Evidence: chart (column)

### NUM-SOURCE `slide 13`

Rendered slide with numbers has a source footer.

### NUM-SOURCE `slide 16`

Rendered slide with numbers has a source footer.

### NUM-SOURCE `slide 2`

Rendered slide with numbers has a source footer.

### NUM-SOURCE `slide 4`

Rendered slide with numbers has a source footer.

### NUM-SOURCE `slide 5`

Rendered slide with numbers has a source footer.

### NUM-SOURCE `slide 7`

Rendered slide with numbers has a source footer.

### NUM-SOURCE `slide 8`

Rendered slide with numbers has a source footer.

### PCT-SUM `s-mix-ok`

'steady_mix' sums to 100 percent.

### PRIOR-DRIFT `arpu`

Blended ARPU is within 5.0% of 'FY25 plan'.

Evidence: now 62 USD/line/month; prior 61 USD/line/month (61 USD/line/month) in 'FY25 plan'

### PRIOR-DRIFT `pilot_months`

Pilot length is within 5.0% of 'FY25 plan'.

Evidence: now 12 month; prior 12 month (12 month) in 'FY25 plan'

### PRIOR-DRIFT `takeup`

Fiber take-up is within 5.0% of 'FY25 plan'.

Evidence: now 0.28 fraction; prior 0.27 fraction (0.27 fraction) in 'FY25 plan'

### PROSE-READABILITY `deck`

Flesch-Kincaid grade 7.4, reading ease 63.

Evidence: words=354

### PROSE-SLOP `s-ask`

slop-guard score 100/100 (clean).

Evidence: words=34

### PROSE-SLOP `s-bridge`

slop-guard score 100/100 (clean).

Evidence: words=10

### PROSE-SLOP `s-chart`

slop-guard score 100/100 (clean).

Evidence: words=11

### PROSE-SLOP `s-gap`

slop-guard score 100/100 (clean).

Evidence: words=43

### PROSE-SLOP `s-overview`

slop-guard score 100/100 (clean).

Evidence: words=14

### PROSE-SLOP `s-sec-comp`

slop-guard score 100/100 (clean).

Evidence: words=10

### PROSE-SLOP `s-sec-res`

slop-guard score 100/100 (clean).

Evidence: words=11

### PROSE-SLOP `s-sec-sit`

slop-guard score 100/100 (clean).

Evidence: words=11

### PROSE-SLOP `s-summary`

slop-guard score 100/100 (clean).

Evidence: words=41

### PROSE-SLOP `s-title`

slop-guard score 100/100 (clean).

Evidence: words=10

### PROSE-SLOP `s-tornado`

slop-guard score 100/100 (clean).

Evidence: words=10

### PROSE-SLOP `s-two`

slop-guard score 100/100 (clean).

Evidence: words=19

### SENS-MONTECARLO `annual_contribution`

Monte Carlo n=2000 seed=0: p10 45.18 million, p50 73.29 million, p90 107.73 million. P(outcome ≥ 60.00 million) = 71%.

### SENS-TORNADO `cts`

Largest swing in annual_contribution is cts (80.64 million between low and high).

Evidence: cts=80.64 million; arpu=60.48 million; takeup=41.47 million; homes_passed=21.50 million

### SLIDE-CLAIM `s-ask`

Quantified slide has at least one claim.

### SLIDE-CLAIM `s-bridge`

Quantified slide has at least one claim.

### SLIDE-CLAIM `s-chart`

Quantified slide has at least one claim.

### SLIDE-CLAIM `s-gap`

Quantified slide has at least one claim.

### SLIDE-CLAIM `s-mix`

Quantified slide has at least one claim.

### SLIDE-CLAIM `s-mix-ok`

Quantified slide has at least one claim.

### SLIDE-CLAIM `s-summary`

Quantified slide has at least one claim.

### SLIDE-CLAIM `s-tornado`

Quantified slide has at least one claim.

### SLIDE-CLAIM `s-two`

Quantified slide has at least one claim.

### STRUCT-DENSITY `s-ask`

Text density is in range.

Evidence: words=36 bullets=2

### STRUCT-DENSITY `s-bridge`

Text density is in range.

Evidence: words=23 bullets=0

### STRUCT-DENSITY `s-chart`

Text density is in range.

Evidence: words=22 bullets=0

### STRUCT-DENSITY `s-gap`

Text density is in range.

Evidence: words=44 bullets=3

### STRUCT-DENSITY `s-methods`

Text density is in range.

Evidence: words=37 bullets=3

### STRUCT-DENSITY `s-mix`

Text density is in range.

Evidence: words=17 bullets=0

### STRUCT-DENSITY `s-mix-ok`

Text density is in range.

Evidence: words=16 bullets=0

### STRUCT-DENSITY `s-overview`

Text density is in range.

Evidence: words=14 bullets=1

### STRUCT-DENSITY `s-sec-app`

Text density is in range.

Evidence: words=9 bullets=0

### STRUCT-DENSITY `s-sec-comp`

Text density is in range.

Evidence: words=10 bullets=0

### STRUCT-DENSITY `s-sec-res`

Text density is in range.

Evidence: words=11 bullets=0

### STRUCT-DENSITY `s-sec-sit`

Text density is in range.

Evidence: words=12 bullets=0

### STRUCT-DENSITY `s-slop`

Text density is in range.

Evidence: words=52 bullets=2

### STRUCT-DENSITY `s-summary`

Text density is in range.

Evidence: words=46 bullets=3

### STRUCT-DENSITY `s-title`

Text density is in range.

Evidence: words=10 bullets=0

### STRUCT-DENSITY `s-tornado`

Text density is in range.

Evidence: words=27 bullets=0

### STRUCT-DENSITY `s-two`

Text density is in range.

Evidence: words=19 bullets=1

### STRUCT-GOVERNING `storyline`

The governing thought is a sentence.

### STRUCT-ONE `s-ask`

Title states one message.

### STRUCT-ONE `s-bridge`

Title states one message.

### STRUCT-ONE `s-chart`

Title states one message.

### STRUCT-ONE `s-gap`

Title states one message.

### STRUCT-ONE `s-mix`

Title states one message.

### STRUCT-ONE `s-mix-ok`

Title states one message.

### STRUCT-ONE `s-overview`

Title states one message.

### STRUCT-ONE `s-slop`

Title states one message.

### STRUCT-ONE `s-summary`

Title states one message.

### STRUCT-ONE `s-tornado`

Title states one message.

### STRUCT-ORDER `storyline`

Appendix material is at the end of the deck.

### STRUCT-SECTION `storyline`

Every content slide sits in a section.

### STRUCT-SUMMARY `s-summary`

The deck opens the argument with an executive summary.

### STRUCT-TITLE `s-ask`

Action title has a verb, so it can carry the storyline.

### STRUCT-TITLE `s-bridge`

Action title has a verb, so it can carry the storyline.

### STRUCT-TITLE `s-chart`

Action title has a verb, so it can carry the storyline.

### STRUCT-TITLE `s-gap`

Action title has a verb, so it can carry the storyline.

### STRUCT-TITLE `s-mix`

Action title has a verb, so it can carry the storyline.

### STRUCT-TITLE `s-mix-ok`

Action title has a verb, so it can carry the storyline.

### STRUCT-TITLE `s-slop`

Action title has a verb, so it can carry the storyline.

### STRUCT-TITLE `s-summary`

Action title has a verb, so it can carry the storyline.

### STRUCT-TITLE `s-tornado`

Action title has a verb, so it can carry the storyline.

### STRUCT-TITLE `s-two`

Action title has a verb, so it can carry the storyline.

### TABLE-SCHEMA `pilot`

Table 'pilot' matches schema 'build_costs' (2 rows).

### UNCITED-CONSTANT `spec`

Every metric and assumption carries a source and a known evidence tag.

### WWHTBT-TEST `cond-arpu`

Load-bearing condition has a test.

### WWHTBT-TEST `cond-churn`

Load-bearing condition has a test.

### WWHTBT-TEST `cond-cts`

Load-bearing condition has a test.

### WWHTBT-TEST `cond-orphan`

Load-bearing condition has a test.

### WWHTBT-TEST `cond-takeup`

Load-bearing condition has a test.

## Analysis detail

```json
{
  "base_outcome": 64512000.000000015,
  "tornado": [
    {
      "input": "cts",
      "low": 32.0,
      "high": 52.0,
      "low_outcome": 120960000.00000003,
      "high_outcome": 40320000.00000001,
      "swing": 80640000.00000003
    },
    {
      "input": "arpu",
      "low": 55.0,
      "high": 70.0,
      "low_outcome": 36288000.00000001,
      "high_outcome": 96768000.00000003,
      "swing": 60480000.00000002
    },
    {
      "input": "takeup",
      "low": 0.18,
      "high": 0.36,
      "low_outcome": 41472000.0,
      "high_outcome": 82944000.0,
      "swing": 41472000.0
    },
    {
      "input": "homes_passed",
      "low": 1000000.0,
      "high": 1400000.0,
      "low_outcome": 53760000.0,
      "high_outcome": 75264000.00000001,
      "swing": 21504000.000000015
    }
  ],
  "break_even": {
    "solve_for": "takeup",
    "target": 70000000.0,
    "value": 0.3038194444444444,
    "base_input": 0.28,
    "base_outcome": 64512000.000000015
  },
  "payback_years": 6.510416666666665,
  "monte_carlo": {
    "n": 2000,
    "seed": 0,
    "p10": 45180848.26408377,
    "p50": 73288617.39882559,
    "p90": 107734138.02223013,
    "mean": 75230101.24830443,
    "success_rate": 0.7105,
    "success_threshold": 60000000.0
  }
}
```
