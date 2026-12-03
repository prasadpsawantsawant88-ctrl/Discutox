"""HTTP API. All routes are under /api; the built frontend is served at /."""
from __future__ import annotations

import asyncio
import csv
import io
import json
import time
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from ..core.config import APP_VERSION, get_api_key, mask_key, save_api_key
from ..core.settings import save_settings
from ..evidence import platforms as P
from ..research.orchestrator import ResearchRequest, ResearchRun
from ..storage.db import new_id
from ..streaming.events import EventStream

api = APIRouter(prefix="/api")


def S(request: Request):
    return request.app.state.discutox


# ------------------------------------------------------------------ health
@api.get("/health")
async def health(request: Request) -> dict[str, Any]:
    st = S(request)
    return {"ok": True, "version": APP_VERSION, "gemini_configured": st.router.configured, "searxng": st.searx_ok}


@api.get("/config")
async def config(request: Request) -> dict[str, Any]:
    st = S(request)
    s = st.settings()
    return {
        "version": APP_VERSION,
        "gemini_configured": st.router.configured,
        "api_key_masked": mask_key(get_api_key()),
        "zero_cost_mode": s.zero_cost_mode,
        "default_depth": s.default_depth,
        "search": {"searxng": st.searx_ok, "ddgs": "ddgs" in s.search_providers, "grounding": s.gemini_grounding},
        "platforms": [{"key": k, "name": P.platform_name(k) if k not in ("forums", "blogs") else k.title()}
                      for k in P.selectable_platforms()],
        "requests_today": st.db.requests_today(),
        "daily_request_budget": s.daily_request_budget,
    }


# ---------------------------------------------------------------- research
class ResearchBody(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = None
    depth: Literal["quick", "deep", "comprehensive"] | None = None
    mode: Literal["auto", "expand", "challenge", "reuse"] = "auto"
    platforms_include: list[str] = Field(default_factory=list, max_length=20)
    platforms_exclude: list[str] = Field(default_factory=list, max_length=20)
    time_range: Literal["day", "week", "month", "year"] | None = None
    geography: str = Field(default="", max_length=60)
    language: str = Field(default="", max_length=10)
    firsthand_only: bool = False
    answer_style: Literal["", "balanced", "concise", "detailed"] = ""


_recent_starts: list[float] = []


@api.post("/research")
async def research(body: ResearchBody, request: Request):
    st = S(request)
    if not st.router.configured:
        raise HTTPException(400, "Add your Gemini API key in Settings first.")
    now = time.time()
    _recent_starts[:] = [t for t in _recent_starts if now - t < 60]
    if len(_recent_starts) >= 12:
        raise HTTPException(429, "Too many research requests in the last minute. Please wait a moment.")
    active = [r for r in st.runs.values() if not r[0].done()]
    if len(active) >= 2:
        raise HTTPException(429, "Two research runs are already in progress. Wait for one to finish or cancel it.")
    _recent_starts.append(now)

    cid = body.conversation_id
    if cid and not st.db.get_conversation(cid):
        raise HTTPException(404, "Conversation not found.")
    question = body.question.strip()
    label = {"expand": "Expand research", "challenge": "Challenge this answer"}.get(body.mode)
    if not cid:
        cid = st.db.create_conversation(question[:80])
    st.db.add_message(cid, "user", label or question, meta={"mode": body.mode})
    run_id = new_id()
    s = st.settings()
    depth = body.depth or s.default_depth
    st.db.create_run(run_id, cid, question, body.mode, depth)
    req = ResearchRequest(question=question if not label else (question or label), conversation_id=cid, depth=depth,
                          mode=body.mode, platforms_include=body.platforms_include, platforms_exclude=body.platforms_exclude,
                          time_range=body.time_range, geography=body.geography, language=body.language,
                          firsthand_only=body.firsthand_only, answer_style=body.answer_style)
    stream = EventStream(cid, run_id)
    cancel = asyncio.Event()
    run = ResearchRun(st.services(), req, stream, run_id, cid, cancel)
    task = asyncio.create_task(run.execute())
    st.runs[run_id] = (task, cancel)

    async def gen():
        yield EventStream.encode({"type": "CUSTOM", "name": "meta", "value": {"conversationId": cid, "runId": run_id, "depth": depth}})
        while True:
            try:
                ev = await asyncio.wait_for(stream.queue.get(), timeout=15)
            except asyncio.TimeoutError:
                yield ": keep-alive\n\n"
                continue
            if ev is None:
                break
            yield EventStream.encode(ev)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@api.post("/research/{run_id}/cancel")
async def cancel_research(run_id: str, request: Request) -> dict[str, Any]:
    st = S(request)
    entry = st.runs.get(run_id)
    if not entry:
        raise HTTPException(404, "Run not found.")
    task, ev = entry
    ev.set()
    await asyncio.sleep(1.5)        # let the run stop cleanly at its next checkpoint
    if not task.done():
        task.cancel()
    return {"cancelled": True}


# ----------------------------------------------------------- conversations
@api.get("/conversations")
async def conversations(request: Request, q: str = "") -> list[dict[str, Any]]:
    return S(request).db.list_conversations(q.strip()[:100])


@api.get("/conversations/{cid}")
async def conversation(cid: str, request: Request) -> dict[str, Any]:
    db = S(request).db
    conv = db.get_conversation(cid)
    if not conv:
        raise HTTPException(404, "Conversation not found.")
    return {"conversation": conv, "messages": db.messages(cid),
            "runs": [{k: v for k, v in r.items() if k != "plan"} for r in db.runs(cid)]}


class ConversationPatch(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    pinned: bool | None = None


@api.patch("/conversations/{cid}")
async def patch_conversation(cid: str, body: ConversationPatch, request: Request) -> dict[str, Any]:
    db = S(request).db
    if not db.get_conversation(cid):
        raise HTTPException(404, "Conversation not found.")
    db.update_conversation(cid, title=body.title.strip() if body.title else None,
                           pinned=int(body.pinned) if body.pinned is not None else None)
    return db.get_conversation(cid)


@api.delete("/conversations/{cid}")
async def delete_conversation(cid: str, request: Request) -> dict[str, Any]:
    S(request).db.delete_conversation(cid)
    return {"deleted": True}


@api.get("/conversations/{cid}/export")
async def export(cid: str, request: Request, format: Literal["md", "csv", "json"] = "md"):
    db = S(request).db
    conv = db.get_conversation(cid)
    if not conv:
        raise HTTPException(404, "Conversation not found.")
    msgs = db.messages(cid)
    safe_title = "".join(ch if ch.isalnum() else "_" for ch in conv["title"])[:50] or "research"
    if format == "md":
        out = [f"# {conv['title']}", "", f"_Exported from DISCUTOX {APP_VERSION}. Sources are public discussions retrieved at research time; "
                                         "a citation shows where a claim came from, not that it is true._", ""]
        for m in msgs:
            if m["role"] == "user":
                out += [f"## Q: {m['content']}", ""]
            else:
                out += [m["meta"].get("export_markdown") or m["content"], ""]
                lim = (m["meta"].get("report") or {}).get("limitations") or []
                if lim:
                    out += ["_Limitations: " + " ".join(lim) + "_", ""]
        return Response("\n".join(out), media_type="text/markdown",
                        headers={"Content-Disposition": f'attachment; filename="{safe_title}.md"'})
    if format == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["id", "title", "url", "platform", "published", "access", "provider", "query", "retrieved_at", "excerpt"])
        for e in db.evidence(cid):
            w.writerow([e["eid"], e["title"], e["url"], e["platform"], e["published"] or "", e["access"], e["provider"],
                        e["query"] or "", time.strftime("%Y-%m-%d %H:%M", time.localtime(e["retrieved_at"])),
                        (e["content"] or e["snippet"])[:300].replace("\n", " ")])
        return Response(buf.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": f'attachment; filename="{safe_title}_sources.csv"'})
    payload = {"conversation": conv, "messages": msgs, "runs": db.runs(cid), "evidence": db.evidence(cid)}
    return Response(json.dumps(payload, indent=2, default=str), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{safe_title}.json"'})


# ----------------------------------------------------------------- settings
@api.get("/settings")
async def get_settings(request: Request) -> dict[str, Any]:
    st = S(request)
    return {"settings": st.settings().model_dump(), "api_key_masked": mask_key(get_api_key()),
            "gemini_configured": st.router.configured}


@api.put("/settings")
async def put_settings(patch: dict[str, Any], request: Request) -> dict[str, Any]:
    st = S(request)
    try:
        saved = save_settings(st.db, patch)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    st.invalidate_settings()
    await st.check_searxng()
    return {"settings": saved.model_dump()}


class KeyBody(BaseModel):
    api_key: str = Field(min_length=20, max_length=200)


@api.put("/settings/api-key")
async def put_key(body: KeyBody, request: Request) -> dict[str, Any]:
    st = S(request)
    try:
        save_api_key(body.api_key)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    st.router.set_api_key(body.api_key.strip())
    result = await st.router.discover()
    return {"api_key_masked": mask_key(body.api_key.strip()), "discovery": result}


@api.delete("/settings/api-key")
async def delete_key(request: Request) -> dict[str, Any]:
    save_api_key(None)
    S(request).router.set_api_key(None)
    return {"deleted": True}


# ------------------------------------------------------------------- models
@api.get("/models")
async def models(request: Request) -> dict[str, Any]:
    return S(request).router.status()


@api.post("/models/refresh")
async def refresh_models(request: Request) -> dict[str, Any]:
    st = S(request)
    result = await st.router.discover()
    return {"discovery": result, **st.router.status()}


# -------------------------------------------------------------------- usage
@api.get("/usage")
async def usage(request: Request) -> dict[str, Any]:
    st = S(request)
    s = st.settings()
    return {**st.db.usage_summary(), "daily_request_budget": s.daily_request_budget,
            "zero_cost_mode": s.zero_cost_mode,
            "note": "Token counts come from Gemini usage metadata where available (marked 'estimated' otherwise). "
                    "Local counters cannot guarantee you are never billed: keep billing disabled on your Google project."}


@api.get("/prompts")
async def prompts(request: Request) -> dict[str, Any]:
    st = S(request)
    return {"prompts": st.prompts.catalogue(), "stats": st.db.prompt_stats()}


@api.get("/providers/health")
async def providers_health(request: Request) -> dict[str, Any]:
    st = S(request)
    await st.check_searxng()
    s = st.settings()
    return {"searxng": {"enabled": "searxng" in s.search_providers, "url": s.searxng_url, "reachable": st.searx_ok},
            "ddgs": {"enabled": "ddgs" in s.search_providers},
            "gemini_grounding": {"enabled": s.gemini_grounding},
            "connectors": s.enable_connectors}


@api.get("/robots.txt", include_in_schema=False)
async def robots() -> PlainTextResponse:
    return PlainTextResponse("User-agent: *\nDisallow: /\n")
