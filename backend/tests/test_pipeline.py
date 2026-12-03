"""End-to-end research pipeline with FIXTURE search/fetch/model data (no network)."""
import asyncio
import json

from app.ai.errors import LLMError
from app.core.settings import UserSettings
from app.research.orchestrator import ResearchRequest, ResearchRun
from app.storage.db import new_id
from app.streaming.events import EventStream

from tests.fakes import APIErr, FakeBackend, FakeConnector, FakeSearch


async def run_research(st, question, depth="quick", cid=None, mode="auto", **kw):
    cid = cid or st.db.create_conversation(question)
    st.db.add_message(cid, "user", question)
    rid = new_id()
    st.db.create_run(rid, cid, question, mode, depth)
    stream = EventStream(cid, rid)
    cancel = asyncio.Event()
    run = ResearchRun(st.services(), ResearchRequest(question=question, conversation_id=cid, depth=depth, mode=mode, **kw),
                      stream, rid, cid, cancel)
    events = []

    async def drain():
        while True:
            ev = await stream.queue.get()
            if ev is None:
                return
            events.append(ev)

    await asyncio.gather(run.execute(), drain())
    return cid, rid, events, run


def final(events):
    return next((e["value"] for e in events if e["type"] == "CUSTOM" and e["name"] == "answer_final"), None)


async def test_quick_research_end_to_end(state_factory):
    st = state_factory()
    cid, rid, events, run = await run_research(st, "Is Power BI still worth learning in the age of AI?")
    types = [e["type"] for e in events]
    assert types[0] == "RUN_STARTED" and types[-1] == "RUN_FINISHED"
    ans = final(events)
    assert ans and ans["citations"], "answer must carry citations"
    urls = {c["url"] for c in ans["citations"]}
    fixture_urls = {"https://www.reddit.com/r/PowerBI/comments/abc123/is_power_bi_worth_learning_in_2026/?utm_source=x",
                    "https://example-forum.test/t/power-bi-and-ai/42", "https://blog.example.test/power-bi-dead",
                    "https://news.ycombinator.com/item?id=4242"}
    assert urls <= fixture_urls, "every citation must resolve to a retrieved source"
    assert "[S" not in ans["markdown"] and "S999" not in ans["markdown"]
    assert "S999" in ans["validation"]["invalid_ids_removed"]
    assert ans["validation"]["quotes_unverified"], "invented quote must be flagged"
    assert "this quote was never in the evidence" not in ans["markdown"]   
    assert len(ans["followups"]) == 3
    # homepage and SSRF bait never become sources
    sources = [s for e in events if e["type"] == "STATE_SNAPSHOT" for s in e["snapshot"].get("sources", [])]
    assert all("127.0.0.1" not in s["url"] and s["url"] != "https://www.reddit.com/" for s in sources)
    # access levels are honest: reddit is snippet-only, never fetched
    reddit = [s for s in sources if "reddit.com" in s["url"]]
    assert reddit and all(s["access"] == "snippet" for s in reddit)
    assert not any("reddit.com" in u for u in st._fakes["fetcher"].fetched)
    # quick budget: classification is local -> plan + synthesis = 2 AI calls
    report = st.db.runs(cid)[0]["report"]
    assert report["ai_requests"]["used"] == 2 <= report["ai_requests"]["budget"]
    assert report["unsafe_urls_blocked"] >= 1 and report["homepages_removed"] >= 1
    assert {"plan_research@v3", "conversational_answer@v3"} <= set(report["prompts_used"])
    msgs = st.db.messages(cid)
    assert msgs[-1]["role"] == "assistant" and msgs[-1]["meta"]["citations"]


async def test_prompt_injection_source_is_flagged(state_factory):
    st = state_factory()
    cid, _, events, _ = await run_research(st, "Is Power BI still worth learning in the age of AI?")
    srcs = {s["url"]: s for e in events if e["type"] == "STATE_SNAPSHOT" for s in e["snapshot"].get("sources", [])}
    blog = srcs.get("https://blog.example.test/power-bi-dead")
    assert blog and any("injection" in f for f in blog["flags"])
    prompt = [c for c in st._fakes["backend"].calls if "<evidence" in c.prompt][-1].prompt
    assert "(S1)" in prompt and "My team cut two report-builder roles" in prompt   # data kept, marker neutralised


async def test_deep_research_runs_analysis_stage(state_factory):
    st = state_factory()
    cid, _, events, _ = await run_research(st, "Is Power BI still worth learning in the age of AI?", depth="deep")
    report = st.db.runs(cid)[0]["report"]
    assert "analyze" in report["stages"]
    assert any(p.startswith("evidence_analysis") for p in report["prompts_used"])
    runs = st.db.runs(cid)
    themes = runs[0]["analytics"].get("themes")
    assert themes and themes[0]["sources"] == 2      # S99 from the model was discarded


async def test_followup_reuses_evidence_without_search(state_factory):
    st = state_factory()
    cid, _, _, _ = await run_research(st, "Is Power BI still worth learning in the age of AI?")
    search = st._fakes["search"]
    n_search, n_calls = len(search.calls), len(st._fakes["backend"].calls)
    _, _, events, _ = await run_research(st, "why do people say that?", cid=cid)
    assert len(search.calls) == n_search, "reuse must not search again"
    assert len(st._fakes["backend"].calls) - n_calls == 2        # route + answer
    ans = final(events)
    assert ans["citations"]
    report = st.db.runs(cid)[-1]["report"]
    assert report["workflow"] == "followup_reuse"


async def test_challenge_mode(state_factory):
    st = state_factory()
    cid, _, _, _ = await run_research(st, "Is Power BI still worth learning in the age of AI?")
    _, _, events, _ = await run_research(st, "Is Power BI still worth learning in the age of AI?", cid=cid, mode="challenge")
    report = st.db.runs(cid)[-1]["report"]
    assert report["workflow"] == "challenge_research"
    assert any(p.startswith("challenge_answer") for p in report["prompts_used"])


async def test_search_outage_gives_honest_no_evidence_answer(state_factory):
    st = state_factory(search=FakeSearch(fail="unavailable"), connector=FakeConnector(fail=True))
    cid, _, events, _ = await run_research(st, "Is Power BI still worth learning in the age of AI?")
    ans = final(events)
    assert "couldn't retrieve any usable discussions" in ans["markdown"]
    assert ans["citations"] == []
    calls = st._fakes["backend"].calls
    assert all("<evidence " not in c.prompt for c in calls), "no synthesis call without evidence"


async def test_synthesis_failure_returns_sources_not_fabrication(state_factory):
    over = lambda: APIErr(503, "overloaded", "UNAVAILABLE")  # noqa: E731
    backend = FakeBackend(failures={"gemini-2.5-flash": [None, over(), over()], "gemini-2.5-flash-lite": [over(), over()]})
    st = state_factory(backend=backend)
    cid, _, events, _ = await run_research(st, "Is Power BI still worth learning in the age of AI?")
    ans = final(events)
    assert ans and "couldn't write a summary" in ans["markdown"]
    assert ans["citations"]
    assert any("AI summary unavailable" in x for x in st.db.runs(cid)[0]["report"]["limitations"])


async def test_invalid_key_stops_with_clear_error(state_factory):
    backend = FakeBackend(failures={m: [APIErr(400, "API key not valid", "INVALID_ARGUMENT")] * 3
                                    for m in ["gemini-2.5-flash-lite", "gemini-2.5-flash"]})
    st = state_factory(backend=backend)
    cid, _, events, _ = await run_research(st, "Is Power BI still worth learning in the age of AI?")
    err = next(e for e in events if e["type"] == "RUN_ERROR")
    assert err["code"] == "auth"
    assert st.db.runs(cid)[0]["status"] == "failed"


async def test_daily_budget_exhausted(state_factory):
    st = state_factory(settings=UserSettings(daily_request_budget=1, enable_connectors=["hackernews"]))
    st.db.record_usage(run_id=None, model="m", stage="x", prompt_id=None, prompt_version=None, input_tokens=0,
                       output_tokens=0, estimated=True, success=True, error_kind=None, latency_ms=1)
    _, _, events, _ = await run_research(st, "Is Power BI still worth learning in the age of AI?")
    assert next(e for e in events if e["type"] == "RUN_ERROR")["code"] == "budget"


async def test_cancellation(state_factory):
    st = state_factory()
    cid = st.db.create_conversation("q")
    st.db.add_message(cid, "user", "q")
    rid = new_id()
    st.db.create_run(rid, cid, "q", "auto", "quick")
    stream = EventStream(cid, rid)
    cancel = asyncio.Event()
    cancel.set()
    run = ResearchRun(st.services(), ResearchRequest(question="Is Power BI worth it?", conversation_id=cid), stream, rid, cid, cancel)
    await run.execute()
    assert st.db.runs(cid)[0]["status"] == "cancelled"


async def test_platform_filters_affect_search(state_factory):
    st = state_factory()
    cid, _, _, _ = await run_research(st, "Is Power BI still worth learning in the age of AI?",
                                      platforms_exclude=["hackernews", "reddit"])
    report = st.db.runs(cid)[0]["report"]
    assert "hackernews" not in report["platforms"] and "reddit" not in report["platforms"]
    ev = st.db.evidence(cid)
    assert all(e["platform"] not in ("hackernews", "reddit") for e in ev)


async def test_planner_cannot_inject_workflow_or_platforms(state_factory):
    def responder(req):
        from tests.fakes import default_responder, schema_title
        if schema_title(req) == "ResearchPlan":
            return json.dumps({"workflow_id": "delete_everything", "platforms": ["../../etc", "reddit"],
                               "queries": [{"query": "q" * 500, "platform": "http://evil"}]})
        return default_responder(req)

    st = state_factory(backend=FakeBackend(responder=responder))
    cid, _, events, _ = await run_research(st, "Is Power BI still worth learning in the age of AI?")
    report = st.db.runs(cid)[0]["report"]
    assert report["workflow"] == "standard_research"
    assert any("unknown workflow" in n for n in report["notes"])
    assert all(q["platform"] in ("web", "reddit", "hackernews") for q in report["queries"])
    assert all(len(q["query"]) <= 220 for q in report["queries"])


async def test_comparison_routes_to_comparison_workflow(state_factory):
    st = state_factory()
    cid, _, _, _ = await run_research(st, "Should I learn Power BI or Tableau?")
    report = st.db.runs(cid)[0]["report"]
    assert report["workflow"] == "comparison_research"
    assert any(p.startswith("comparison_answer") for p in report["prompts_used"])


async def test_platform_include_restricts_results(state_factory):
    st = state_factory()
    cid, _, _, _ = await run_research(st, "Is Power BI still worth learning in the age of AI?", platforms_include=["reddit"])
    ev = st.db.evidence(cid)
    assert ev and all(e["platform"] == "reddit" for e in ev)
    report = st.db.runs(cid)[0]["report"]
    assert all(q["platform"] == "reddit" for q in report["queries"])
