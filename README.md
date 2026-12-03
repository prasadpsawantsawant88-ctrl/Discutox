<p align="center">
  <img src="assets/branding/discutox-logo.png" alt="DISCUTOX" width="420">
</p>

<p align="center"><b>Beyond Search. Understand the Conversation.</b></p>

DISCUTOX is a local, free-first research assistant that reads what people are saying online (forums, Q&A sites, reviews, developer communities, social posts) and answers your question conversationally, with clickable citations to the original discussions.

Ask *"Is Power BI still worth learning in the age of AI?"* and you get a direct answer, the main themes, where people disagree, which claims are firsthand versus opinion, and a numbered source for every claim. Follow up, expand the research, or ask DISCUTOX to challenge its own answer.

<p align="center">
  <img src="docs/screenshots/answer-citations.png" alt="Answer with citation preview" width="820"><br>
  <sub>UI preview rendered with test fixtures (labelled FIXTURE), not live research.</sub>
</p>

## Why it is different

- **Citations you can trust to exist.** Gemini only ever sees evidence ids (`S4`). DISCUTOX maps ids to URLs itself, strips any id or link the model invents, checks quotations against the retrieved text, and removes sentences whose quotes it cannot find.
- **Honest about access.** Every source is labelled *full text*, *partial*, *snippet only*, *metadata* or *restricted*. Login-walled platforms (Reddit, LinkedIn, Glassdoor, X, Quora) are used through search snippets only. Nothing behind a login or paywall is fetched, and `robots.txt` is respected.
- **Multi-model, not one hardcoded model.** Models are discovered from your key. A router sends each task to the cheapest capable model (Flash-Lite for routing, Flash for answers) and falls back when a model is overloaded or rate-limited, without dodging project-wide quotas.
- **Prompt routing instead of one giant prompt.** A versioned prompt corpus, deterministic classification for obvious questions, Gemini-assisted routing for ambiguous ones, and conditional stages (analysis, gap-filling search, citation correction) that only run when they add value. A quick answer typically costs **2 Gemini requests**.
- **Zero-Cost Mode by default.** Only free-tier models, grounding off, a local daily request budget, and clear guidance on keeping billing disabled.

## Quick start (Windows)

1. Install **Python 3.11+** from [python.org](https://www.python.org/downloads/) (tick *Add python.exe to PATH*) or run `winget install Python.Python.3.12`.
2. Download or clone this folder.
3. Double-click **`setup.bat`**. It creates a virtual environment, installs packages, asks for your Gemini key (input hidden), and checks the configuration. Safe to rerun.
4. Double-click **`start.bat`**. Your browser opens at `http://127.0.0.1:8765`.
5. Ask a question. **`stop.bat`** shuts it down.

Node.js is **not** needed: the frontend ships pre-built in `frontend/out`. Docker is optional (only for self-hosted SearXNG).

Get a free Gemini key at [aistudio.google.com/apikey](https://aistudio.google.com/apikey). For strict free-only use, create it in a Google Cloud project **without billing enabled**. You can also add or change the key later in **Settings**.

<details>
<summary>macOS / Linux</summary>

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env && python scripts/configure_key.py
python scripts/run.py          # then open http://127.0.0.1:8765
```
</details>

## Optional: self-hosted search with SearXNG

DISCUTOX works out of the box with the built-in DDGS metasearch provider. For more control, run your own [SearXNG](https://github.com/searxng/searxng):

```bash
docker compose up -d searxng      # listens on 127.0.0.1:8888 only
```

`setup.bat` can do this for you and `start.bat` restarts it automatically. When SearXNG is reachable it is tried first, with DDGS as fallback.

## How a research run works

```
question
  → local classification (rules)          0 requests  ┐ ambiguous? → classify_question (Flash-Lite)
  → plan_research: workflow, platforms, queries        1 request (Flash-Lite)
  → search: SearXNG / DDGS + public APIs (HN, Stack Exchange, Lemmy, Bluesky, GitHub)
  → retrieve permitted pages (SSRF-checked, robots.txt, Trafilatura) or keep snippets
  → dedupe, BM25 ranking, platform diversity cap, passage selection (all local)
  → [deep] evidence_analysis → [if gaps] targeted gap search
  → synthesis prompt chosen for the situation (conversational / comparison / follow-up / challenge / insufficient evidence), streamed
  → deterministic citation validation → [deep, if weak claims] citation_correction
  → answer + sources + analytics + full research log
```

Every stage transition is checked against `config/workflows.yaml`; the model can recommend a workflow but cannot invent one, loop, or exceed the run's request budget.

| Depth | Search queries | Sources analysed | Gemini requests (max) | Typical time |
|---|---:|---:|---:|---|
| Quick | ≤ 4 | ≤ 8 | 4 | 15–45 s |
| Deep | ≤ 8 | ≤ 20 | 8 | 30–110 s |
| Comprehensive | ≤ 15 | ≤ 40 | 12 | 90–200 s |

These are ceilings, configurable in `config/research_budgets.yaml`. Timings are design targets; they have not been measured against live services yet (see [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md)).

## Platforms

| Platform | How DISCUTOX gets content |
|---|---|
| Hacker News, Stack Exchange, Lemmy, Bluesky, GitHub Discussions* | Official public APIs (full text) |
| Reddit, Quora, LinkedIn, Glassdoor, AmbitionBox, X, YouTube, Trustpilot, Amazon reviews | Search-index snippets only (no page fetching) |
| DEV, Medium, blogs, niche forums discovered by search | Page retrieval when `robots.txt` allows, otherwise snippet |

\*GitHub Discussions needs a read-only `GITHUB_TOKEN` in `.env`. Details and caveats: [docs/PLATFORMS.md](docs/PLATFORMS.md).

## Tests

```bash
cd backend && python -m pytest -q        # 105 tests, no network or key needed
python scripts/evaluate.py               # offline evaluation (fixtures)
python scripts/evaluate.py --live        # live evaluation (needs key + internet)
```

On Windows, `run_tests.bat` does the same. Automated tests use clearly labelled fixtures and never present fixture output as research.

## Documentation

- [User guide](docs/USER_GUIDE.md) · [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Architecture and decisions](docs/ARCHITECTURE.md) · [API](docs/API.md)
- [Model management and fallback](docs/MODELS.md) · [Prompt engineering](docs/PROMPTS.md) · [Platforms](docs/PLATFORMS.md)
- [Implementation status](IMPLEMENTATION_STATUS.md) · [Innovations](INNOVATIONS.md) · [Third-party licences](THIRD_PARTY_LICENSES.md)

## Privacy and responsible use

Everything runs on your computer and binds to `127.0.0.1`. Your key lives in `.env`, never in the database or logs. DISCUTOX does not log in to any platform, bypass paywalls or rate limits, or build profiles of individual users. Answers summarise a sample of public discussion: they are not a survey, and a citation shows where a claim came from, not that it is true.

## License

MIT, see [LICENSE](LICENSE). Third-party components keep their own licences.
