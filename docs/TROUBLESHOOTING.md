# Troubleshooting

| Symptom | Fix |
|---|---|
| `setup.bat` says Python not found | Install Python 3.11+ from python.org with *Add python.exe to PATH*, or `winget install Python.Python.3.12`, then rerun. |
| Package installation fails | Check internet/proxy, then rerun `setup.bat` (safe to rerun). Corporate proxies may need `pip config set global.proxy ...`. |
| Browser shows "Can't reach the DISCUTOX backend" | Run `start.bat`. Check the minimised *DISCUTOX server* window and `data\discutox.log`. |
| Port 8765 in use | Add `DISCUTOX_PORT=8780` to `.env` and restart. |
| "Add your Gemini API key in Settings first" | Settings → Gemini API key → *Save & test key*. |
| "The Gemini API key was rejected" | Create a new key at aistudio.google.com/apikey and save it again. |
| "Daily Gemini quota for this project is used up" | Google's free quota is shared by the whole project and resets at midnight Pacific. DISCUTOX deliberately does not switch models to get around it. |
| "All eligible Gemini models are cooling down" | Models hit per-model limits or overload; wait the stated time. Settings → Models shows each model's status. |
| "No free-tier Gemini model is available" | Refresh the model list in Settings. If Google shows `limit: 0` for your project, the free tier may not be available in your region or project. |
| "Daily local AI request budget reached" | Raise the budget in Settings → Cost safety, or wait for the reset. |
| Answers say little was found | Try Deep depth, remove platform filters, widen the date range, or rephrase with concrete names. Check Research tab → Search coverage for provider errors. |
| Search coverage shows `ddgs: rate_limit` | The search engine slowed DDGS down; it backs off for 90 s. Running SearXNG (`docker compose up -d searxng`) spreads load across engines. |
| SearXNG "not reachable" | Start Docker Desktop, run `docker compose up -d searxng`, and check `http://127.0.0.1:8888`. |
| SearXNG returns HTTP 403 | JSON output is disabled: use the provided `infrastructure/searxng/settings.yml` (it enables `json`). |
| Bluesky / GitHub show errors in coverage | Bluesky search sometimes requires sign-in; GitHub needs `GITHUB_TOKEN` in `.env`. Disable the connector in Settings if you don't need it. |
| Many sources are "Snippet only" | Expected for Reddit, LinkedIn, Glassdoor, X and Quora (see docs/PLATFORMS.md). |
| Frontend missing after cloning without `frontend/out` | Install Node.js 18+ and rerun `setup.bat`, or run `npm ci && npm run build` in `frontend`. |

Logs: `data\discutox.log` (JSON lines, API keys redacted). For prompt debugging enable *Log rendered prompts locally* under Settings → Advanced.
