# Implementation status

Last updated: 3 December 2026 · version 1.0.0

**Legend**
- ✅ **Implemented and tested** – automated tests pass (fixtures / mocked services)
- 🟡 **Implemented, awaiting live validation** – code complete and tested offline, but not yet run against real Gemini / real search because the build environment had no outbound network access
- 🟠 **Partially implemented**
- ⛔ **Blocked by external restrictions**
- ⚪ **Optional** · ⏸ **Deferred**

> **Important:** the build sandbox could not reach Google, DuckDuckGo or any public API (all connections refused). Everything that talks to the outside world is tested against fixtures and mocked HTTP, including the real `google-genai` SDK against a mocked REST API. The first live run on your machine is the real acceptance test. `python scripts/evaluate.py --live` automates it.

## P0 – essential

| Feature | Status | Tests | Credentials | Free-tier notes / limitations |
|---|---|---|---|---|
| Gemini integration (official SDK, user key) | 🟡 | SDK path tested against mocked REST API (`test_gemini_sdk.py`) | Gemini key | Key stored in `.env` only |
| Dynamic model registry (discovery, categories, capabilities, limits) | ✅ / 🟡 | `test_model_router.py` | Gemini key | Free-tier flags are config rules (Flash & Flash-Lite free, Pro paid since Apr 2026) because pricing is not exposed by the API |
| Task-specific model routing | ✅ | cheapest-first ordering, preview ranked below stable, overrides | – | – |
| Automatic compatible fallback | ✅ | 429 per-model, 503, 5xx retry, 404, billing `limit: 0`, invalid schema, context length, capability filter, stream interruption | – | – |
| Shared quota handling (no circumvention) | ✅ | daily project quota stops; per-minute project limit waits on same model | – | Scope inferred from Google's quota ids; unknown scope is treated as project-wide (safe default) |
| Circuit breaker, cooldown & recovery | ✅ | fake clock test | – | In-memory; resets on restart |
| Versioned prompt corpus & registry validation | ✅ | `test_prompt_engine.py` | – | 10 task prompts, 11 category modules, 3 immutable core blocks |
| Question classification (rules + Gemini when ambiguous) | ✅ rules / 🟡 model | 25-item regression set, 100% (rules) | – | Dataset written alongside the rules: regression test, not an unbiased accuracy figure |
| Gemini-assisted workflow selection with validation | ✅ | malicious/unknown ids rejected | – | – |
| Conditional multi-stage workflows & transition enforcement | ✅ | gap-round limits, no mid-run switching | – | – |
| Task-specific context & token budgets | ✅ | prompt-size checks; evidence block shrinks before dropping sources | – | Local token estimates; measured counts from Gemini recorded when available |
| Search provider (≥1 working, free) | 🟡 | provider interface + failure handling tested with fakes | none | DDGS (default) and SearXNG; real availability unverified here |
| Multi-platform discovery | 🟡 | site-scoped queries, discovery queries, connectors | none (GitHub needs token) | See platform table in docs/PLATFORMS.md |
| Content extraction (Trafilatura) | ✅ / 🟡 | mocked HTTP: robots.txt, 403, redirects | – | Real-world extraction quality unverified |
| Evidence processing (canonical URLs, dedupe, BM25, diversity, passages) | ✅ | `test_evidence_and_citations.py` | – | – |
| Conversational answers with inline citations | ✅ / 🟡 | end-to-end pipeline with fixtures | Gemini key | Answer quality needs live evaluation |
| Citation validation (ids, quotes, support, invented URLs) | ✅ | removal of invented ids/URLs/quotes | – | Lexical support check is a heuristic, not proof |
| Chat UI with contextual follow-ups | ✅ | Playwright run on fixture backend; follow-up reuse test | – | – |
| Research history (SQLite) | ✅ | API tests: list, search, rename, pin, delete | – | – |
| Research controls (depth, platforms, date range, geography) | ✅ | filter test shows excluded platforms are not searched | – | Date range depends on provider support |
| Live progress (SSE, real events only) | ✅ | event stream asserted in API & pipeline tests | – | – |
| Free-only safeguards | ✅ | Zero-Cost Mode excludes paid models; daily budget enforced | – | Local counters cannot see your bill: keep billing disabled |
| Graceful failure handling | ✅ | search outage, all models down, invalid key, budget, cancellation | – | – |
| Branding & responsive design | ✅ | screenshots at 1360 px and 390 px, no horizontal scroll, light/dark | – | – |
| Windows install & startup scripts | 🟡 | `run.py`, `wait_health.py`, `stop.py`, `init_check.py` tested on Linux | – | `.bat` files written for Windows 10/11 but not executed on Windows in this build |

## P1 – important

| Feature | Status | Notes |
|---|---|---|
| Citation previews (hover/focus) | ✅ | Edge-aware positioning; keyboard focus shows preview |
| Supporting excerpts | ✅ | Selected passages stored per source |
| Platform-specific perspectives | ✅ | Coverage note + prompt guidance; analytics per platform |
| Consensus & disagreement detection | 🟡 | `evidence_analysis` (Deep/Comprehensive) |
| Firsthand experience identification | 🟡 | Model estimate, labelled as such; heuristic filter for "firsthand only" |
| Source explorer | ✅ | Search, platform/access filters, cited-only |
| Expand research | ✅ | `followup_expand` workflow, skips already-known URLs |
| Challenge this answer | ✅ | `challenge_research` workflow + contrarian module |
| Comparison mode | ✅ | Auto-detected + Compare dialog |
| Caching | ✅ | Search results 6 h, extracted pages 24 h (SQLite) |
| Research transparency dashboard | ✅ | Research tab: activity, models, prompts, queries, coverage, validation, limitations |
| Conversation search & management | ✅ | |
| Markdown / CSV / JSON export | ✅ | Citations and links preserved |
| Dedicated public API connectors | 🟡 | HN, Stack Exchange, Lemmy, Bluesky, GitHub Discussions |
| AG-UI integration | ✅ (protocol subset) | SSE events use AG-UI event names/fields; no SDK dependency |
| Model health monitoring | ✅ | Settings → Models table |
| Prompt evaluation & regression testing | ✅ offline / 🟡 live | `scripts/evaluate.py` |
| Gap-based prompt chaining | ✅ | Only when analysis reports insufficient evidence and budget/time remain |

## P2 – advanced

| Feature | Status | Notes |
|---|---|---|
| Sentiment analysis | ✅ | VADER, English only, n shown, suppressed under 5 sources |
| Theme clustering | 🟡 | Model-proposed themes with source counts computed locally (no BERTopic) |
| Historical analysis | 🟠 | Year distribution of dated sources; trend module in prompts; no time-series charts |
| Multilingual research | 🟠 | Answer language selectable; queries follow question language; no cross-language search fan-out |
| Business opportunity / pain-point discovery | 🟡 | Dedicated prompt module |
| PDF reports | 🟠 | Print-to-PDF with a print stylesheet; no server-side PDF generation |
| Local semantic embeddings | ⏸ | BM25 + diversity first; add FastEmbed only if live evaluation shows ranking gaps |
| Ollama fallback | ⏸ | Interface allows a second backend; not wired |
| Topic watchlists & scheduled refresh | ⏸ | Not built (would need a running scheduler) |
| Automatic prompt optimisation | ⏸ | Deliberately not done per request; manual versioning + evaluation instead |
| Adaptive model selection from historical quality | ⏸ | Health/latency tracked; not yet used for ranking |

## P3 – future
Not implemented by design: multi-user auth, SaaS, browser extension, mobile apps, continuous cloud monitoring, firehose ingestion, custom models, vector databases.

## Pending live validation (needs your key and internet)
1. Model discovery returns your key's models and Zero-Cost eligibility looks right.
2. DDGS returns results from your network; optionally SearXNG via Docker.
3. Each public API connector responds (Bluesky search in particular may require auth).
4. The seven questions in `scripts/evaluate.py` complete with working source links.
5. Routed vs generic-prompt baseline comparison (`--live` writes `evaluations/results/live_*.json`).
6. `setup.bat` / `start.bat` / `stop.bat` on a real Windows 10/11 machine.
