# Day 2: Choosing the AI model

We ran the same selfie through three Claude models with the same prompt (v1) and compared
the answers with `scripts/compare_results.py`.

| Condition | Haiku 5.5 | Sonnet 5.5 | Opus 5.5 (run 1) | Opus 5.5 (run 2) |
| --- | --- | --- | --- | --- |
| enlarged pores | 2 | 3 | 3 | 3 |
| uneven texture | 1 (nose only) | 2 | 2 | 2 |
| blackheads | 0 | 2 (low confidence) | 1 (low confidence) | 2 |
| oiliness | 3 | 4 | 3 | 3 |
| dark circles | 2 | 3 | 3 | 2 |
| skin type | combination | oily | combination | combination |
| cost per photo | $0.0014 | $0.022 | $0.039 | $0.046 |

## Findings

- All three agree on the main picture (shiny T-zone, visible pores, dark circles, dark spots).
- Haiku under-scores texture and misses blackheads, my two main concerns.
- Sonnet is close to Opus at about half the price, slightly harsher in its scores.
- Opus repeated itself well: no score moved by more than 1 between two runs of the same photo.

## Decision

**Claude Opus 5.5**, for the best detail on my main concerns and the most consistent scores.
At one photo a day that is about $1.40 a month, roughly half with the Batch API later.

The model is a setting (`SKIN_MODEL` in `.env`), and every analysis records which model
produced it, so this can be revisited with more photos without changing any code or tables.
