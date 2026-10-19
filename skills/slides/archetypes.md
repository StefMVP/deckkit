# Slide archetypes

Every main-line slide does **one** job. The job goes in `data-role` on the
`<section>`, which is what lets `slides audit` check archetype rules without a
parallel model of the deck:

```html
<section class="slide" data-name="02-heard" data-page="2"
         data-section="What we heard" data-role="what-we-heard">
```

Three seconds of typing per slide. In exchange you get the "a pitch cannot open
with the seller" check, the "a decision deck needs an ask" check, the "the main
line has to end on an ask" check, and archetype membership against the family.

## Picking one

Ask what the page has to make the reader do: understand, believe, compare,
choose, act. If the answer needs an "and", it is two slides, or you have not
decided what the point is yet.

`slides examples --archetype <id>` prints the row below plus our own slides that
do that job, best ones first. `system/patterns/deck.html` has a worked layout for
sixteen of them.

## The library

| id | Job | Title pattern | Required evidence | Fails when |
| --- | --- | --- | --- | --- |
| `cover` | Cover | [Decision / topic] | Audience, meeting, date, owner, confidentiality | Generic marketing slogan |
| `executive-answer` | Executive answer | We recommend [choice] because [reason], creating [impact] | 3-4 supporting pillars, value, risk, ask | Agenda masquerading as summary |
| `what-we-heard` | What we heard | [Client] must [objective] while [constraint] | Discovery facts, direct issues, stakes | Unverified flattering statements |
| `why-now` | Why now / case for change | [Change] is compressing the window to [outcome] | Trend, deadline, performance gap, economics | Fear language without evidence |
| `scq` | Situation-Complication-Question | [Situation], but [complication] - so how should [audience] [decision]? | Only facts necessary to motivate the question | Chronological history |
| `fact-base` | Fact base | [Metric / trend] shows [implication] | Chart, table, benchmark, source | Chart title that only names the metric |
| `diagnostic` | Diagnostic finding | [Root cause] explains most of [gap] | Driver tree, contribution analysis, interviews | Symptoms presented as causes |
| `segmentation` | Segmentation | [Segments] require different [choices / treatments] | Segment definitions, size, needs, economics | Segments with no decision consequence |
| `benchmark` | Benchmark | [Organization] trails leaders on [few dimensions] | Comparable peer data and caveats | False precision or invalid peers |
| `framework` | Framework / issue tree | [Outcome] depends on [MECE dimensions] | Definitions and relationships | Framework as decoration |
| `options` | Strategic options | Three viable paths trade [benefit] against [cost / risk] | Option descriptions and mutually exclusive choices | One real option plus straw men |
| `evaluation` | Option evaluation | [Option] best meets [criteria] despite [trade-off] | Criteria, weights where appropriate, sensitivity | Unexplained traffic lights |
| `recommendation` | Recommendation | Choose [path] and sequence [moves] to [outcome] | Rationale, trade-offs, implications | Recommendation without rejected alternatives |
| `value-bridge` | Value bridge | [Levers] can deliver [range] by [date] | Baseline, gross-to-net bridge, assumptions | Single-point estimate without confidence |
| `operating-model` | Target operating model | The future model shifts [decisions / work] to [new design] | Processes, roles, governance, data, technology | Organization chart only |
| `journey` | Customer / employee journey | Redesigning [moments] removes [friction] and creates [value] | Stages, needs, pain points, opportunities | Pretty journey with no evidence or owner |
| `roadmap` | Roadmap | Three waves balance near-term value with foundation building | Milestones, dependencies, outcomes, owners | Calendar bars with no logic |
| `workplan` | Workplan | [Phases] answer [questions] and produce [outputs] | Activities, deliverables, decisions, timing | Generic discover-design-deliver |
| `governance` | Governance / decision rights | Clear decision rights keep [program] moving at [cadence] | Forums, roles, decisions, cadence, escalation | Meeting list without decision rights |
| `risk` | Risks and mitigations | [Risks] are manageable if [mitigations] start now | Likelihood, impact, owner, trigger, response | Generic risk boilerplate |
| `case` | Case study | [Action] delivered [quantified result] for [comparable context] | Situation, approach, impact, timeframe | Unverifiable logo wall |
| `team` | Team and roles | A senior, integrated team covers [critical capabilities] | Named roles, commitment, relevant experience | Biography wall with no role logic |
| `status` | Executive status | [Outcome] remains on track, but [issue] needs a decision by [date] | RAG, trend, milestone, decision | Activity list |
| `workshop-instruction` | Workshop instruction | In [time], decide [output] using [criteria] | Steps, timebox, groups, capture template | Ambiguous discussion prompt |
| `ask` | Decision / ask | Today, approve [decision] and authorize [next step] | Decision, owner, date, consequence | Questions? |
| `appendix` | Evidence appendix | [Question answered by appendix page] | Detailed methods, data, definitions, sensitivity | Unlabeled data dump |

## Matching the visual to the evidence

The chart type is an analytical decision, not a cosmetic one. Pick it from the
relationship in the evidence, not from the shape of the data.

| The evidence relationship | Default form | The title has to say |
| --- | --- | --- |
| Change over time | Line, slope | What changed, when, and so what |
| Composition or a bridge | Waterfall, stacked bar | How the parts explain the total |
| Comparison | Bar, dot plot, table | Which one differs, and why it matters |
| Distribution | Histogram, box | The spread, and the outlier that matters |
| Causality | Driver tree, contribution | How much of the gap each driver explains |
| Choice | Option matrix | The trade-off, and the criteria behind it |
| Process | Flow, swimlane | Sequence, handoffs, and who decides |
| Sequencing | Waves and milestones | Outcomes and dependencies, never just dates |
| Case proof | Situation, approach, impact | Comparability, action, result, timeframe |

Zelazny's trigger words, if the message names one, the form is decided: *share of
total* is composition, *ranked* is comparison, *grew* or *since* is time,
*spread* is distribution, *drives* is correlation.

Three or four colors maximum. The accent marks the point being argued, never
the third series. Red means bad.

For anything with real data behind it, read the `dataviz` skill before writing
chart code.
