# Innovations and improvements beyond the brief

Each item lists why it exists, the trade-off, and how it was tested.

## Implemented

**1. Pre-built frontend served by the backend (no Node.js for users).**
The Next.js app is statically exported and served by FastAPI on one port. Users only need Python. *Trade-off:* the repo carries ~0.5 MB of build output; developers rebuild after UI changes. *Tested:* production build + Playwright screenshots.

**2. One planning call instead of a classify → select → query chain.**
`plan_research` returns workflow, platforms, sub-questions and queries in one structured call, and obvious questions are classified by local rules. A quick answer costs 2 Gemini requests versus 5 for a fixed chain (measured on fixtures: 60% fewer requests). *Trade-off:* one larger planning prompt (~870 tokens before context). *Tested:* `scripts/evaluate.py`.

**3. Category guidance as spliced modules, not separate prompts.**
Each research category (employer, product, career…) is a small file with `## planning` and `## synthesis` sections, composed into the task prompts that need them. Fewer prompts to maintain, smaller requests, and the same guidance stays consistent across stages.

**4. Follow-ups embedded in the answer stream.**
Suggested questions come after a `<<<FOLLOWUPS>>>` marker in the synthesis output, saving a request per answer. Retrieved text that tries to inject the marker is neutralised.

**5. Unverifiable quotations are removed with their sentence.**
If a quoted string cannot be fuzzy-matched to retrieved text, the whole sentence is dropped (not just the quote marks), so DISCUTOX never attributes words to people that it cannot show. *Trade-off:* occasionally loses a correct paraphrase. *Tested:* pipeline test with a fabricated quote.

**6. Corrections cannot introduce new sources.**
The optional correction step may revise or remove weakly supported sentences, but any revision citing a source that the original sentence did not cite is rejected.

**7. Sources-only fallback answer.**
If every model fails after evidence was collected, the user still gets the retrieved discussions (titles, snippets, links) instead of an error, with no AI-generated text.

**8. Quota-scope-aware fallback.**
Google's quota ids are parsed: per-model limits allow switching models; project-wide per-minute limits wait on the same model; project-wide daily limits stop. Unknown scope is treated as project-wide. `limit: 0` marks a model as having no free allowance.

**9. Platform diversity cap.**
No platform may fill more than 45% of analysed sources (configurable), so a flood of Reddit snippets cannot drown out a smaller community with full-text discussion.

**10. Local-only security hardening.**
Trusted-host check and Origin check block other websites (and DNS rebinding) from driving the local API; CSP and no-referrer headers; model-output images never load; invented links are stripped.

**11. Research tab that doubles as an audit trail.**
Every run stores its activity log, stage path, prompts with versions, models with token counts and latency, fallbacks, queries with result counts, retrieval outcomes, and citation-check results.

**12. Compare dialog.**
A small structured entry point for side-by-side comparisons that routes to the comparison workflow at Deep depth.

## Deferred ideas (worth doing after live testing)

- **FastEmbed reranking** when BM25 misses paraphrased relevance (measure first).
- **Watchlists** with a lightweight in-process scheduler that only runs while the app is open.
- **Per-model quality scores** from citation-validation outcomes, feeding the router.
- **Reddit official API connector** for users who obtain approved API access (full comments instead of snippets).
- **Answer diffing** when refreshing an old research topic ("what changed since last month").
- **Ollama backend** for classification/planning when Gemini quota is exhausted.
