# Third-party software

DISCUTOX is MIT-licensed. It depends on, but does not copy code from, the following projects. Licences were checked from each project's published metadata; verify again before redistribution.

## Runtime dependencies (installed by setup)

| Package | Licence | Use |
|---|---|---|
| google-genai | Apache-2.0 | Official Gemini SDK |
| FastAPI | MIT | HTTP API |
| Uvicorn | BSD-3-Clause | ASGI server |
| HTTPX | BSD-3-Clause | HTTP client |
| Pydantic | MIT | Validation & structured outputs |
| PyYAML | MIT | Config/prompt registry |
| python-dotenv | BSD-3-Clause | `.env` loading |
| Trafilatura | Apache-2.0 (v1.8+) | Main-text extraction |
| RapidFuzz | MIT | Near-duplicate & quote matching |
| ddgs | MIT | Metasearch fallback |
| vaderSentiment | MIT | Sentiment estimates |
| tzdata | Apache-2.0 | Time zones on Windows |
| Next.js, React, React DOM | MIT | Frontend |
| react-markdown, remark-gfm | MIT | Safe Markdown rendering |
| lucide-react | ISC | Icons |
| Tailwind CSS | MIT | Styling |
| @fontsource-variable/manrope, space-grotesk | SIL OFL 1.1 (fonts) | Typography, self-hosted |

## Optional services

| Project | Licence | Notes |
|---|---|---|
| SearXNG (Docker image) | AGPL-3.0 | Run unmodified as a separate container. DISCUTOX only calls its HTTP API, so DISCUTOX's own code is not subject to AGPL. If you modify SearXNG and offer it to others over a network, AGPL obligations apply to your SearXNG changes. |

## Evaluated, not used (no code copied)

| Project | Licence | Why not used |
|---|---|---|
| Perplexica | MIT | Good reference for chat + citations UX; its Node/TS backend and generic web focus did not fit a Python, prompt-routed, social-discussion pipeline. |
| GPT Researcher | Apache-2.0 | Strong agentic research; heavier dependency tree and report-oriented output. Ideas borrowed: planner → parallel search → synthesis. |
| Stanford STORM | MIT | Multi-perspective outline generation is article-oriented and request-hungry for a free tier. Idea borrowed: explicit opposing-view queries. |
| Local Deep Research, Open Deep Research | MIT | Iterative deep-research loops; DISCUTOX keeps loops bounded by a fixed gap-round limit instead. |
| LangGraph, Google ADK, CopilotKit, assistant-ui | various permissive | A single custom orchestrator with a validated state machine was simpler; avoids stacking frameworks. |
| LiteLLM, Instructor, DSPy, Tenacity, Promptfoo | permissive | Only Gemini is used; the custom router/validation is ~400 lines. Promptfoo/DSPy could be added for larger prompt experiments. |
| Crawl4AI, Playwright (for extraction), Firecrawl | various | Heavier than needed; Trafilatura handles permitted pages. Playwright is used only for UI testing. |
| BERTopic, Sentence Transformers, FAISS, spaCy | permissive | Large downloads; not justified before live evaluation shows ranking/theme gaps. |
| shadcn/ui, Recharts | MIT | Lightweight custom components and CSS bars kept the bundle small. |

The DISCUTOX logo and brand assets are supplied by the project owner and are not covered by the MIT licence.
