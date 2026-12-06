# Evidence rubric

How to judge what Radar's evidence supports. Read before writing a brief or recommendation.

## Contents

1. Two numbers, two questions
2. Grading evidence strength
3. Independence
4. Recency and persistence
5. Severity and willingness to pay
6. Competition
7. Technical feasibility
8. Solo-developer fit
9. Claim labels
10. Worked examples of over-reading

## 1. Two numbers, two questions

| Field | Question it answers | Produced by |
|---|---|---|
| `score.total` (0–100) | How promising is this to research next, given the weights? | Formula over six dimensions (`method: rules`). Withheld when demand evidence is insufficient or coverage < 50%. |
| `evidence_confidence` (insufficient / low / medium / high) | How much should we trust the picture at all? | Rules on the demand dimension (mentions, sources) and dimension coverage. |

A high score with low confidence means "interesting if true". A modest score with high confidence means "real, but maybe crowded or hard". Report both, in that order of importance for decisions: confidence first, score second.

Radar's confidence thresholds (from the scoring rules): demand needs at least 2 mentions to be scored; `high` demand confidence needs 8+ mentions from 2+ sources; overall `high` also needs 75% dimension coverage.

## 2. Grading evidence strength

Give each candidate problem one of these grades in your brief, and explain it in one sentence.

| Grade | Typical Radar picture |
|---|---|
| **Strong** | 8+ quotes, 5+ independent authors, 2+ sources (e.g. HN and GitHub), spread over 4+ weeks, still active in the last 30 days, quotes describe cost, frequency or workarounds |
| **Moderate** | 4–7 quotes, 3+ authors, at least two separate conversations or weeks; or one source but many unrelated threads |
| **Weak** | 2–3 quotes, or one thread, or one product's issue tracker, or a single day |
| **Anecdotal** | 1 quote, or titles only, or evidence that mentions the topic without describing a problem |

Radar's `evidence_confidence` is a useful prior, not the final word: you can see things the formula cannot (same thread, sarcasm, a quote that is actually praise). When your grade differs from Radar's, say why.

## 3. Independence

Count conversations, not comments.

- Use `evidence_summary.independent_authors` and `independent_sources`, then look at the URLs and dates. Hacker News item ids that are close together and published on the same day are usually one thread; GitHub issues in one repository describe one product's users.
- A cluster with 4 authors in one HN thread is **one discussion with four voices**. It shows the problem resonates, not that it recurs.
- Duplicate issues filed against the same product are evidence about that product's backlog, which is useful for "build a plugin/alternative" ideas but weak for "a new market exists".
- Cross-source agreement (HN discussion + GitHub issues in unrelated repos + a Taiwanese news item) is the strongest independence signal Radar offers.

## 4. Recency and persistence

- `first_evidence_at` → `last_evidence_at` is the evidence span. A span of zero days is a burst.
- `get_opportunity_history` shows whether new evidence keeps arriving after creation (`evidence_added` events) and how the score moved.
- `momentum` is `null` until Radar has observed 14 days and 3 signals; treat null as "unknown", not "flat".
- Evidence older than 12 months may describe a problem since solved; check whether newer signals still complain.

## 5. Severity and willingness to pay

Radar's severity dimension comes from a keyword lexicon (frustration, repeated work, cost). It is coarse. Read the quotes and look for:

- **Cost**: money or hours lost, "too expensive", paying for workarounds.
- **Frequency**: "every day", "every time", recurring task.
- **Workarounds**: scripts, spreadsheets, switching tools, manual steps. A workaround proves the need is real.
- **Explicit willingness to pay** or budget owners (teams, businesses, regulated industries).

Complaints that are opinions about the industry ("AI is too expensive for most companies") are market commentary, not a buyer's pain. They can motivate a thesis but should not be cited as user demand without that caveat.

## 6. Competition

- `existing_solutions` and `competition` evidence come only from what Radar collected (launches, products, repositories). "None found" means none in Radar, never "no competitors".
- Similarity ≥ 0.62 is a strong textual match, not proof that the product solves the same problem; open the URL title and summary before calling it a competitor.
- A `competitive_gap` score of 100 often means "no matches in a small corpus". Check `inputs.searched_corpus` in the score card, then search for the job yourself: in a real case, an account-switching opportunity scored 100 while Radar held an issue filed against an existing open-source switcher (claude-swap). Search signals for the job ("switch accounts", "<tool> alternative") and read repository names in the URLs.
- If the decision depends on competition, say what external research would settle it (and do it, labelled External, if you have web tools).

## 7. Technical feasibility

- `oss_resources` and `feasibility` evidence list related models, repositories and papers with license and maturity.
- Open licenses (Apache, MIT, BSD, OpenRAIL, …) lower cost and risk; "未標示" (unlabelled) means unknown, not free.
- Hardware figures (`fp16_gb`, `int4_gb`) are estimates from parameter counts, not measurements. For Edge AI, compare the int4 estimate with the target device memory and say it must be benchmarked.
- A paper proves possibility, not production readiness. Maturity `emerging`/`production` reflects adoption (stars, downloads).

## 8. Solo-developer fit

Radar's `solo_fit`, `capital_need` and `special_data` assessments are rule-based guesses from audience and industry. Refine them with the user's constraints: regulated industries (health, finance, legal, government), hardware, data partnerships and enterprise sales all raise the bar for one person.

## 9. Claim labels

Use these labels inline (in the user's language if you prefer, e.g. 事實／Radar 分析／AI 推論／假設／外部資料):

| Label | Use for | Example |
|---|---|---|
| **Fact (Radar)** | What a source said or a count Radar reports, with citation | "Two GitHub issues ask to switch between several Claude accounts [S265, S266]" |
| **Radar analysis** | Rule-based score, confidence, assessments | "Radar rates demand confidence medium (4 mentions, 1 source)" |
| **AI inference** | Radar narrative fields with `llm:` method, and your own reasoning | "Likely buyers are agencies managing client accounts" |
| **Hypothesis** | Anything that must be validated before building | "Users would pay $5/month for this" |
| **External** | Facts from outside Radar | "Product X already offers profiles (vendor site, 2026-12)" |

## 10. Worked examples of over-reading

- *Title as evidence.* A real cluster titled "Too expensive and volatile for that now." (2 quotes, Hacker News, same day) pairs a comment about Bitcoin's volatility with one about the cost of attacks being "too expensive/infeasible". The shared words formed the cluster; neither quote is a buyer describing a product problem. Read the quotes before citing a title.
- *Same day, many authors.* "4 independent authors, 1 source, evidence span 2026-12-04 → 2026-12-04" is most likely one discussion. Grade: Weak, regardless of the 4.
- *One vendor's backlog.* A real opportunity named "Claude Multi-Profile Manager" (Radar confidence medium) rests on 4 GitHub issues, all in one repository, spanning 2025-06 to 2026-08. Only two of them ask for multiple accounts; the others ask for passkey sign-in and for connecting projects. Grade it Weak to Moderate for "account switching in Claude apps", and treat it as evidence about one product's users, not a broad market.
- *High score, low confidence.* Score 66, confidence low, 2 demand mentions: report as a lead and propose validation, not as a top opportunity.
- *Popular repository.* A repository with 20k stars shows interest in a technology, not unmet demand; it may even be the competitor.
- *Rules-mode names.* When `narrative.method` is `rules`, the opportunity name may be a raw sentence from a comment. Rename it in your brief and say you did.
