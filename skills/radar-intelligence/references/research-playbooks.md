# Research playbooks

Query recipes per task. `radar` below means `python "<skill-dir>/scripts/radar_cli.py"` (or the matching MCP tool). Always start with `radar status`.

## Contents

- Discover product or AI opportunities
- Find market pain points
- Side-project ideas
- Startup research
- Competitor analysis
- Validate demand for an existing product or feature
- Feature optimisation
- Edge AI and on-device applications
- Technology trends
- MVP planning

## Discover product or AI opportunities

```bash
radar opportunities --sort confidence --page-size 10
radar opportunities --q "<domain in English>" --min-confidence low
radar pain-points --min-sources 2 --sort sources
radar trends --days 14
```

Shortlist 3–5, then for each: `opportunity <id>`, `evidence <id> --kind demand`, `history <id>`. Prefer clusters with cross-source evidence over high scores.

## Find market pain points

```bash
radar pain-points --q "<problem in plain words>" --mode semantic
radar pain-points --q "<keyword>" --mode keyword
radar pain-points --category too_expensive|too_complex|missing_features|repetitive_work|privacy|offline_support|localization|integration_gap|seeking_alternative|underserved_group
radar signals --q "<problem>" --type user_pain_point,feature_request --has-pain-point true
```

Single-mention problems are not clustered by default; use `--min-mentions 1` on pain-points or search signals to see emerging complaints, and label them anecdotal.

## Side-project ideas

Constraints to apply: one developer, low capital, no special data, ships in weeks.

```bash
radar opportunities --min-confidence low --sort confidence
radar opportunity <id>        # read assessments: solo_fit, capital_need, special_data
radar technologies --q "<enabling tech>" --open-license true --sort popular
```

Drop ideas in regulated industries or that need hardware or data partnerships unless the user has an edge there.

## Startup research

```bash
radar startups --q "<space>"                     # Launch HN detections and imported lists
radar startups --industry <Industry> --batch W26
radar signals --type startup_launch,funding --q "<space>" --from <date>
```

Radar's startup list is partial (Launch HN and manual imports). Say so, and use external research for funding or traction.

## Competitor analysis

```bash
radar opportunity <id>                           # existing_solutions with similarity
radar evidence <id> --kind competition
radar pain-point <cluster-id>                    # complaints that existing tools fail to address
radar signals --q "<competitor or category> alternative" --type user_pain_point,product_update
radar startups --q "<category>"
```

The competitive gap is what the quotes say incumbents do badly. Separate Radar-found competitors from ones you know or find externally.

## Validate demand for an existing product or feature

```bash
radar pain-points --q "<the problem your product solves>" --mode semantic
radar signals --q "<feature name or job to be done>" --sort engagement
radar signals --q "<product or competitor name>"
radar trends --days 30
```

Report: confirming evidence, contradicting or missing evidence, who is asking (audience), and what would change the conclusion. Absence of complaints in Radar is weak evidence either way.

## Feature optimisation

Look for feature requests and workarounds near the user's product category:

```bash
radar signals --q "<feature area>" --type feature_request --source github
radar pain-points --q "<feature area>" --category missing_features
radar pain-points --q "<feature area>" --category too_complex
```

Rank improvements by independent requesters and severity cues, not by thumbs-up counts alone.

## Edge AI and on-device applications

```bash
radar opportunities --technology "On-device AI"
radar signals --technology "On-device AI" --type user_pain_point,feature_request
radar pain-points --q "offline" --category offline_support
radar pain-points --category privacy
radar technologies --q "<task, e.g. speech, OCR, vision>" --kind model --open-license true --sort popular
```

For each candidate model, report license, parameter-based memory estimate (int4/fp16) and the target device; mark speed and accuracy as hypotheses to benchmark. Topic names come from Radar's lexicon (`radar capabilities`): `Edge AI`, `On-device AI`, `Small Language Models`, `Private AI`, `OCR`, `Computer Vision`, `Speech & Audio`.

## Technology trends

```bash
radar trends --days 7
radar trends --days 30 --region taiwan
radar technologies --sort recent --page-size 20
radar signals --type technology_release,research_paper,open_source_project --from <date>
```

Trends count only Radar's sources by publication date. Describe them as "in Radar's sources", never as market-wide search or sales volume.

## MVP planning

1. Pick one opportunity with at least moderate evidence (rubric section 2).
2. `opportunity <id>` and `brief <id>` give the evidence list, rules-based assessments and, if AI narrative exists, a draft MVP. Treat AI drafts as inference.
3. Scope the MVP to the single most-cited pain in the quotes; each MVP item should trace to at least one quote.
4. Write a validation plan whose first step reaches the people who posted the evidence (the threads and issues are public).
