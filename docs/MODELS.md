# Gemini model management

## Discovery and eligibility

On startup and whenever you save a key, DISCUTOX calls `models.list()` and keeps text models that support `generateContent`. Image, TTS, audio, live, embedding, `-latest` aliases and experimental models are ignored (`config/models.yaml → exclude_fragments`).

Each model id is matched to a family rule:

| Category | Pattern | Free tier (as of Dec 2026) | Typical use |
|---|---|---|---|
| lite | `gemini-<ver>-flash-lite` | yes | classification, planning, routing, corrections |
| flash | `gemini-<ver>-flash` | yes | evidence analysis, answers |
| pro | `gemini-<ver>-pro` | **no** (paid-only since Apr 2026) | deep answers when Zero-Cost Mode is off |

Pricing and quotas are not available from the API, so free-tier eligibility is a conservative config rule checked against [pricing](https://ai.google.dev/gemini-api/docs/pricing) and [rate limits](https://ai.google.dev/gemini-api/docs/rate-limits). If Google later returns a `limit: 0` free-tier quota error for a model, DISCUTOX marks it *billing required* and stops using it in Zero-Cost Mode.

Stable models rank above previews (previews have tighter, changeable limits); within each category the newest version comes first.

## Task routing

`config/models.yaml → task_preferences` lists categories per task, cheapest first:

| Task | Order |
|---|---|
| classification, planning, query generation, citation correction | lite → flash |
| evidence analysis, quick synthesis | flash → lite |
| deep synthesis | pro → flash → lite (pro skipped in Zero-Cost Mode) |

Capability filters apply: structured tasks need `structured_output`, streaming answers need `streaming`, grounding needs `grounding`, and large inputs need a big enough context window. You can pin a model per task, choose a preferred model, or disable models in **Settings**.

Thinking is turned off (or set to low) for intermediate steps to save tokens; Gemini 2.5 Pro cannot disable thinking, so it gets a small budget. If a model rejects the thinking setting, the request is retried once without it.

## Failure handling

| Error | Detected from | Action |
|---|---|---|
| Per-model rate limit (429, quota id contains `PerModel`) | quota details / message | Cool the model down (RetryInfo delay or until midnight Pacific for daily limits) and try the next compatible model |
| Project-wide per-minute limit | 429 without `PerModel` | Wait the advised delay (≤ 20 s) and retry the **same** model; otherwise stop |
| Project-wide daily quota | 429 with `PerDay` and no `PerModel` | Stop with a clear message; **never** switch models to get around it |
| `limit: 0` free-tier quota | message | Mark model as billing-required; try next |
| 503 / overloaded | status | Cooldown, next model |
| 5xx / timeout | status | One retry on the same model with backoff + jitter, then next |
| 404 / deprecated | status | Mark unavailable for the session |
| Invalid structured output | Pydantic validation | Try another model (counts as an attempt) |
| Context too long | 400 + token wording | Retry on a model with a larger window, then compress evidence |
| Invalid key / permission | 400/401/403 | Stop: fix the key in Settings |

Every attempt, including failures, is recorded in the `usage` table and counts against both the run's request budget and the daily budget. The circuit breaker cools a model down after an immediate rate-limit/overload or after three consecutive failures; after the cooldown one probe request is allowed.

## Shared research state

A model switch never restarts the research. The orchestrator keeps the plan, evidence, citation map and completed stages; only the failed step is retried. If a streamed answer fails midway, the partial text is discarded (`text_reset` event) and the answer is regenerated from scratch, so text from two models is never stitched together.

## Zero-Cost Mode

On by default. Only free-tier models are eligible and Gemini grounding stays off. The local daily budget (default 200 requests, reset at midnight Pacific) is a safety net, **not** a billing guarantee: Google bills the project, which DISCUTOX cannot see. For a strict guarantee, use a key from a project with billing disabled.
