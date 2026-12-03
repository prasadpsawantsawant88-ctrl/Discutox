# Architecture

DISCUTOX is one Python process (FastAPI) that serves a static Next.js frontend and an `/api` surface, with SQLite for storage. Optional SearXNG runs in Docker.

```
Browser (Next.js static export)
   │  fetch + SSE (AG-UI event names)
   ▼
FastAPI  ── api/routes.py ── security middleware (trusted host, Origin check, CSP)
   │
   ├─ research/orchestrator.py      single controller; validated stage machine
   │     ├─ prompt_engine/          registry · classifier · workflow · schemas
   │     ├─ ai/                     model_registry · model_router · model_health · gemini_client · errors · token_manager
   │     ├─ providers/              searxng · ddgs · gemini_grounding (opt-in)
   │     ├─ connectors/             Hacker News · Stack Exchange · Lemmy · Bluesky · GitHub Discussions
   │     ├─ extraction/fetcher.py   SSRF-checked, robots.txt-aware, Trafilatura
   │     ├─ evidence/               canonical URLs · dedupe · BM25 · diversity · passages · platform policy
   │     ├─ citations/validator.py  id mapping · quote check · support check · corrections
   │     ├─ intelligence/analytics  programmatic metrics only (VADER, counts)
   │     └─ streaming/events.py     AG-UI-compatible SSE events
   └─ storage/db.py                 SQLite: conversations, messages, runs, evidence, usage, settings, cache
```

## Key decisions

| Decision | Why | Alternatives considered |
|---|---|---|
| Single orchestrator + explicit state machine (`config/workflows.yaml`) | Predictable cost, easy to audit, no recursive agents | LangGraph, Google ADK (more moving parts for the same graph) |
| Official `google-genai` SDK + custom router | Gemini-only; full control of quota semantics | LiteLLM (extra proxy layer), Instructor (Pydantic validation is enough) |
| Evidence ids instead of URLs in prompts | Model cannot invent a link that reaches the user | Asking the model for URLs (fabrication risk) |
| Structured outputs (JSON schema) for every intermediate step | Validated with Pydantic; invalid output triggers fallback | Free-text parsing |
| Deterministic first, model second | Classification, dedupe, ranking, validation and analytics are local; saves requests | Model for everything |
| Static frontend served by FastAPI | One port, no Node.js runtime for users | Separate Next.js server |
| SQLite, in-process cache | Zero setup on a laptop | Redis/Postgres (not justified) |
| AG-UI event names over plain SSE | AG-UI-compatible without adding its SDK; plain SSE stays the transport | CopilotKit runtime |
| BM25 + diversity cap; embeddings deferred | Fast, no model downloads; embeddings only if evaluation shows a need | FastEmbed / Sentence Transformers |

## Data flow and trust boundaries

1. **User input** is normalised and length-limited.
2. **Search results and page text are untrusted.** They are cleaned (control characters, tag-like strings, our marker strings), citation-like tokens are neutralised, suspicious instructions are flagged, and the text is wrapped in `<evidence>` blocks that the immutable core prompt declares to be data.
3. **Model output is untrusted.** Workflow ids, platforms, queries and source ids are validated against allow-lists; invented ids and URLs are removed; images in Markdown are never rendered.
4. **Outbound fetches** go through `assert_public_url` on every redirect hop (no private, loopback, link-local, CGNAT or metadata addresses; ports 80/443/8080/8443 only). Residual risk: DNS rebinding between our check and the connection is not fully prevented; the fetcher only reads public HTML and never sends credentials.

## Storage

`data/discutox.db` (WAL mode). Tables: `conversations`, `messages` (assistant meta holds citations, sources, analytics, report), `runs` (plan, report, analytics per run), `evidence` (per conversation, ids `S1…Sn` stay stable across follow-ups), `usage` (every Gemini attempt, including failures), `search_usage`, `settings`, `cache`. Retention is configurable; pinned research is kept.

## Concurrency and limits

At most two research runs at a time and 12 starts per minute. Within a run: web searches 3 at a time, page retrieval up to the depth's concurrency, connectors in parallel. Each depth has a wall-clock deadline; retrieval stops early to leave time for synthesis, and pages that missed the deadline fall back to snippets.
