# Product Brief template

Use this exact section order. Write in the user's language; section names may carry a translation in parentheses, e.g. `## Executive Summary（執行摘要）`. Every important claim carries a label (Fact (Radar) / Radar analysis / AI inference / Hypothesis / External) and a citation like `[S1234]` that resolves in **Sources**.

```markdown
# Product Brief: <clear product name you chose; note if renamed from Radar's>

> Radar data as of <last_collected_at> (<live | fixture>); generated <date>. Opportunity score ranks research priority; it is not a probability of success.

## Executive Summary
Three to five sentences: the problem, who has it, how strong the evidence is (grade + Radar confidence), the proposed solution, and your recommendation (pursue / validate first / park / drop).

## Problem Statement
The problem in the users' own terms. Quote one or two representative verbatim quotes with citations. Say what is not known.

## Target Users
Who expressed the problem (audience tags, communities, roles). Distinguish observed users (Fact) from assumed buyers (Hypothesis).

## Supporting Evidence
Table or list: claim → evidence → source id/URL → date → what the source actually says.
Include counts: quotes, independent authors, independent sources, evidence span (first → last), recent activity.

| Claim | Evidence | Source | Date |
|---|---|---|---|

## Evidence Confidence
- Radar: `evidence_confidence` = <level>; score <n>/100 (coverage <x>%). Explain the two separately.
- Your grade: Strong / Moderate / Weak / Anecdotal, with the reason (independence, span, recency, severity cues).
- Biggest gap in the evidence.

## Existing Solutions
Radar-found competitors and resources (with similarity and URL), then any External ones, clearly separated. State Radar's coverage limit.

## Competitive Gap
What existing solutions fail at, grounded in quotes. If the gap is inferred, label it.

## Proposed Solution
The smallest product that removes the cited pain. Label it AI inference / Hypothesis.

## Technical Feasibility
Approach, key components, candidate models or libraries (license, maturity, hardware estimate), unknowns that need a spike or benchmark.

## MVP Scope
Must-have items (each traced to a quote or evidence id), explicit non-goals, rough effort for the user's team size.

## Differentiation
Why this beats existing options for the target users; what is hard to copy. Mark speculative claims.

## Risks
Market (weak demand, crowded), technical, platform dependency (APIs, terms), data/privacy/regulatory, distribution. Include risks implied by thin evidence.

## Validation Plan
Ordered steps with a success threshold for each (e.g. "5 of 8 interviewees describe the problem unprompted"). First step should reach the people in the evidence threads. Include what result would make you stop.

## Recommendation
One of: Pursue / Validate first / Park / Drop, with the decisive reason and the next concrete action.

## Sources
- [S1234] <title> — <source>, <author>, <YYYY-MM-DD>, <URL>
- Radar opportunity [O12], pain-point cluster [P34] (Radar ids, not URLs)
- External: <title>, <publisher>, <date>, <URL>
```

## Section guidance

- **Keep facts and inference apart.** If a sentence mixes both, split it.
- **Name the evidence span.** "4 quotes from one Hacker News thread on 2026-12-04" is more honest than "4 independent users".
- **Never fill a section with invented specifics.** Market size, prices, revenue, user counts and competitor features need a source; otherwise write "Unknown — validate by …".
- **Hand-off ready.** Spec and planning skills will treat MVP items and acceptance thresholds as requirements; make them testable.
- **Radar's own brief** (`brief <id>`) is a useful appendix: it lists all evidence with dates. Do not paste it as your analysis.
