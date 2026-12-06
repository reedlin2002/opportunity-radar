# Functional benchmark: radar-intelligence (2026-12-06)

Skill Creator workflow: each prompt in `evals/evals.json` was run by an independent subagent with the skill and by one without it (same model, `claude-opus-5-5`), against a live Radar (657 signals). Assertions were graded with programmatic checks (brief sections, URLs, Radar ids verified against the API) plus reading. One run per configuration, so there is no variance estimate.

| Eval | With skill | Without skill |
|---|---|---|
| 1. Local-LLM tool: validate demand and write a brief | 6/6 | 2/6 |
| 2. Three strongest opportunities for a solo developer | 5/5 | 2/5 |
| 3. 本週 AI 趨勢與台灣動態 | 4/4 | 1/4 |
| **Total** | **15/15 (100%)** | **5/15 (33%)** |

| Run | Tokens | Seconds |
|---|---|---|
| Eval 1 with / without | 168,907 / 113,709 | 352.8 / 323.0 |
| Eval 2 with / without | 139,683 / 89,922 | 173.8 / 106.4 |
| Eval 3 with / without | 127,599 / 113,546 | 139.2 / 187.5 |

Token and time figures cover only the part of each run after a usage-limit interruption (all six runs were paused and resumed).

## What the numbers mean

- Four assertions require Radar access (using Radar evidence or Radar items, the collection-start caveat), so the baseline fails them by construction. They measure whether the agent used Radar, which is the skill's purpose.
- Assertions that do not depend on Radar access also separate the two: the baseline said "Yes, the demand is real" based on GitHub stars, gave no score/confidence separation, flagged no single-source evidence and produced 6 of the 15 brief sections. The with-skill runs graded the same space Weak to Moderate, labelled facts, Radar analysis, AI inference and hypotheses, and produced the full brief.
- `no-market-wide-claims` passed vacuously for the web-research baseline (non-discriminating).
- Every Radar id and model named by the with-skill runs exists in Radar (checked against the API): no fabricated citations.
- The with-skill run for eval 2 found an existing competitor in Radar's own data (`claude-swap`, [S581]) that the hand-written example 3 had missed; the example and `references/evidence-rubric.md` were corrected.
- Cost: with-skill runs used 12–55% more tokens because they ran 15–29 Radar queries.

Outputs, gradings and the review page are in `skills/radar-intelligence-workspace/iteration-1/` (not committed; open `review.html`).
