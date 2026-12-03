# HTTP API

Base URL `http://127.0.0.1:8765/api`. Interactive docs at `/api/docs`. Requests from other origins are rejected; the server binds to localhost.

## Research

`POST /api/research` → `text/event-stream`

```json
{
  "question": "Is Power BI still worth learning in the age of AI?",
  "conversation_id": null,
  "depth": "quick | deep | comprehensive",
  "mode": "auto | expand | challenge | reuse",
  "platforms_include": ["reddit", "hackernews"],
  "platforms_exclude": [],
  "time_range": "week | month | year",
  "geography": "India",
  "language": "en",
  "firsthand_only": false,
  "answer_style": "concise | balanced | detailed"
}
```

Events (AG-UI names, one JSON object per `data:` line):

| type | fields | meaning |
|---|---|---|
| `CUSTOM` name=`meta` | `conversationId`, `runId`, `depth` | first event |
| `RUN_STARTED` | `threadId`, `runId` | |
| `STEP_STARTED` / `STEP_FINISHED` | `stepName` | classify, plan, search, retrieve, process, analyze, synthesize, validate |
| `CUSTOM` name=`activity` | `kind`, `message`, `t`, … | real research operations (model chosen, fallback, queries, counts) |
| `STATE_SNAPSHOT` | `snapshot.sources` / `analytics` / `report` | evidence list and final metrics |
| `TEXT_MESSAGE_START/CONTENT/END` | `messageId`, `delta` | streamed answer (contains `[S#]` ids while streaming) |
| `CUSTOM` name=`text_reset` | `reason` | discard streamed text (model fallback or corrections) |
| `CUSTOM` name=`answer_final` | `markdown`, `citations`, `followups`, `validation` | final answer with `[n]` citations |
| `RUN_FINISHED` | `result` | |
| `RUN_ERROR` | `message`, `code` | `auth`, `quota`, `budget`, `models_unavailable`, `cancelled`, `internal` |

`POST /api/research/{run_id}/cancel` stops a run at its next checkpoint.

## Conversations

| Method | Path | Notes |
|---|---|---|
| GET | `/conversations?q=` | list, pinned first; `q` searches titles and messages |
| GET | `/conversations/{id}` | conversation, messages (with meta), runs |
| PATCH | `/conversations/{id}` | `{ "title": "...", "pinned": true }` |
| DELETE | `/conversations/{id}` | removes messages, runs and evidence |
| GET | `/conversations/{id}/export?format=md\|csv\|json` | Markdown with sources, CSV of sources, full JSON |

## Settings, models, usage

| Method | Path | Notes |
|---|---|---|
| GET/PUT | `/settings` | validated user settings |
| PUT/DELETE | `/settings/api-key` | `{ "api_key": "..." }`, stored in `.env`, response shows a masked key and discovery result |
| GET | `/models` | registry, eligibility, health, requests today |
| POST | `/models/refresh` | rediscover from the key |
| GET | `/usage` | today by model / stage / prompt, 7-day history, search provider usage, errors |
| GET | `/prompts` | prompt catalogue and per-version statistics |
| GET | `/providers/health` | SearXNG reachability, enabled providers |
| GET | `/config`, `/health` | app status for the UI |
