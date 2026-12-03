"""DISCUTOX evaluation harness.

  python scripts/evaluate.py            offline checks (no key, no network)
  python scripts/evaluate.py --live     also runs live Gemini + search checks (needs GEMINI_API_KEY and internet)

Offline results use FIXTURE data from backend/tests/fakes.py and are labelled as such.
Live results are written to evaluations/results/live_<timestamp>.json and never mixed with fixtures.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import yaml  # noqa: E402

from app.ai.token_manager import estimate_tokens  # noqa: E402
from app.prompt_engine.classifier import classify_locally  # noqa: E402
from app.prompt_engine.registry import PromptRegistry  # noqa: E402

RESULTS = ROOT / "evaluations" / "results"
DATASET = ROOT / "evaluations" / "question_classification" / "dataset.yaml"
LIVE_QUESTIONS = [
    "Is an MBA in Business Analytics worth it in India?",
    "What are employees saying about working at Infosys?",
    "What problems do people face while using electric vehicles?",
    "Is Power BI still worth learning in the age of AI?",
    "What are common complaints about food delivery applications?",
    "How do developers compare React and Vue?",
    "What are people discussing about the latest iPhone launch?",
]


def offline() -> dict:
    out: dict = {"kind": "offline", "data": "FIXTURE / local rules only", "ts": time.strftime("%Y-%m-%d %H:%M")}
    items = yaml.safe_load(DATASET.read_text())["items"]
    hits = [(it["q"], classify_locally(it["q"], has_history=bool(it.get("followup"))).category, it["accept"]) for it in items]
    correct = sum(1 for _, c, acc in hits if c in acc)
    out["local_classification"] = {"accuracy": round(correct / len(items), 3), "n": len(items),
                                   "llm_escalations": sum(1 for it in items if classify_locally(it["q"]).needs_llm),
                                   "misses": [{"q": q, "got": c, "expected": a} for q, c, a in hits if c not in a],
                                   "caveat": "Dataset written alongside the rules; treat as a regression test, not an unbiased accuracy estimate."}
    reg = PromptRegistry()
    sizes = {}
    sample = {"question": "Is an MBA in Business Analytics worth it in India?", "conversation_context": "(none)",
              "categories": "general, product, employer, career", "category": "career",
              "category_guidance": reg.module_for("career").section("planning"), "workflow_catalogue": "- standard_research: ...",
              "platform_catalogue": "- reddit: Reddit\n- quora: Quora", "query_budget": 4, "filters": "none", "today": "2026-12-03",
              "evidence_index": "S1 · Reddit · title", "flagged_claims": "Item 0 ...", "evidence_block": "", "analysis_notes": "",
              "answer_style": "balanced", "coverage_note": "", "language": "en", "previous_answer": "", "gap_round_allowed": "false"}
    for p in reg.prompts.values():
        if p.kind != "task":
            continue
        _, text = reg.render(p.id, sample, stage=p.stage)
        overhead = estimate_tokens(reg.core_text("global_constraints", "evidence_rules", "citation_rules") + text)
        sizes[p.id] = {"template_tokens_without_evidence": overhead, "max_input_tokens": p.max_input_tokens}
    whole_corpus = sum(estimate_tokens(p.text) for p in reg.prompts.values()) + sum(estimate_tokens(c.text) for c in reg.core.values())
    out["prompt_sizes"] = {"per_prompt": sizes, "entire_corpus_tokens": whole_corpus,
                           "note": "Each request sends one task prompt + 1-3 core rule blocks + selected evidence, never the corpus."}
    out["request_counts_fixture"] = asyncio.run(_fixture_request_counts())
    return out


async def _fixture_request_counts() -> dict:
    """Gemini requests per scenario with the routed workflow vs. a fixed 5-call chain baseline (FIXTURE data)."""
    sys.path.insert(0, str(ROOT / "backend"))
    from app.core.services import AppState
    from app.core.settings import UserSettings
    from app.storage.db import Database
    from tests.conftest import make_router
    from tests.fakes import FakeBackend, FakeConnector, FakeFetcher, FakeSearch
    from tests.test_pipeline import run_research

    db = Database(":memory:")
    s = UserSettings(enable_connectors=["hackernews"])
    st = AppState(db=db, prompts=PromptRegistry(), router=make_router(db, FakeBackend(), s))
    st._settings_cache = s
    st.search_providers = lambda ctx: [FakeSearch()]
    st.connectors = lambda: {"hackernews": FakeConnector()}
    st.fetcher = lambda: FakeFetcher()
    scenarios = {}
    cid, *_ = await run_research(st, "Is Power BI still worth learning in the age of AI?")
    scenarios["new question, quick"] = db.runs(cid)[-1]["report"]["ai_requests"]["used"]
    await run_research(st, "why do people say that?", cid=cid)
    scenarios["follow-up reusing evidence"] = db.runs(cid)[-1]["report"]["ai_requests"]["used"]
    cid2, *_ = await run_research(st, "Is Power BI still worth learning in the age of AI?", depth="deep")
    scenarios["new question, deep"] = db.runs(cid2)[-1]["report"]["ai_requests"]["used"]
    cid3, *_ = await run_research(st, "Should I learn Power BI or Tableau?")
    scenarios["comparison, quick"] = db.runs(cid3)[-1]["report"]["ai_requests"]["used"]
    baseline = 5   # classify + plan + analyse + synthesise + verify for every question
    return {"routed": scenarios, "fixed_chain_baseline_per_question": baseline,
            "saving_vs_baseline": {k: f"{(1 - v / baseline):.0%}" for k, v in scenarios.items()},
            "note": "Request counts are measured on FIXTURE data; answer quality needs live evaluation."}


async def live() -> dict:
    """Runs the real pipeline. Requires network + key. Compares routed answers with a single generic prompt."""
    from app.ai.model_router import CallContext, CallSpec, RunBudget
    from app.citations.validator import validate
    from app.core.services import build_state
    from app.prompt_engine.schemas import QuestionClassification
    from app.research.orchestrator import ResearchRequest, ResearchRun
    from app.storage.db import Database, new_id
    from app.streaming.events import EventStream

    st = build_state(Database(":memory:"))
    if not st.router.configured:
        return {"kind": "live", "skipped": "GEMINI_API_KEY not set"}
    disc = await st.router.discover()
    await st.check_searxng()
    out: dict = {"kind": "live", "ts": time.strftime("%Y-%m-%d %H:%M"), "discovery": disc, "questions": []}

    # 1) model-based classification accuracy on a small subset (costs ~10 requests)
    items = yaml.safe_load(DATASET.read_text())["items"][:10]
    ok = 0
    for it in items:
        spec_text = st.prompts.render("classify_question", {"question": it["q"], "conversation_context": "(none)",
                                                             "categories": "general, product, employer, career, comparison, technology, pain_points, market, fact_check, investment, trend, contrarian"},
                                      stage="classify")[1]
        spec = CallSpec(task="classification", stage="classify", prompt_id="classify_question", prompt_version=2,
                        system=st.prompts.core_text("global_constraints"), prompt=spec_text, max_output_tokens=300,
                        requires=["structured_output"])
        try:
            res, _ = await st.router.generate_structured(spec, QuestionClassification, CallContext(None, RunBudget(3)))
            ok += res.primary_category in it["accept"]
        except Exception as exc:  # noqa: BLE001
            out.setdefault("errors", []).append(str(exc)[:200])
    out["model_classification_accuracy"] = {"accuracy": round(ok / len(items), 3), "n": len(items)}

    # 2) routed pipeline vs generic single prompt
    for q in LIVE_QUESTIONS:
        cid = st.db.create_conversation(q)
        st.db.add_message(cid, "user", q)
        rid = new_id()
        st.db.create_run(rid, cid, q, "auto", "quick")
        stream = EventStream(cid, rid)
        t0 = time.time()
        run = ResearchRun(st.services(), ResearchRequest(question=q, conversation_id=cid), stream, rid, cid, asyncio.Event())

        async def drain():
            while await stream.queue.get() is not None:
                pass
        await asyncio.gather(run.execute(), drain())
        r = st.db.runs(cid)[-1]
        rep = r["report"]
        row = {"question": q, "status": r["status"], "error": r["error"], "latency_s": round(time.time() - t0, 1),
               "sources": rep.get("sources_analyzed"), "requests": rep.get("ai_requests"), "tokens": rep.get("tokens"),
               "validation": rep.get("validation"), "workflow": rep.get("workflow"), "category": rep.get("category")}
        # generic baseline on the SAME evidence
        evs = {e.eid: e for e in run.evidence.values()}
        if evs and r["status"] == "completed":
            block = run._evidence_block(list(evs.values()), 7000)
            spec = CallSpec(task="synthesis_quick", stage="synthesize", prompt_id="baseline_generic", prompt_version=1,
                            system="", prompt=f"Answer using these sources and cite them like [S1].\nQuestion: {q}\n{block}",
                            max_output_tokens=1500, requires=["streaming"])
            try:
                text, _, _ = await st.router.generate_text(spec, CallContext(None, RunBudget(2)))
                v = validate(text, evs)
                row["baseline_generic"] = v.report()
            except Exception as exc:  # noqa: BLE001
                row["baseline_generic"] = {"error": str(exc)[:200]}
        out["questions"].append(row)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    args = ap.parse_args()
    RESULTS.mkdir(parents=True, exist_ok=True)
    off = offline()
    (RESULTS / "offline_latest.json").write_text(json.dumps(off, indent=2))
    print(json.dumps({k: off[k] for k in ("local_classification", "request_counts_fixture")}, indent=2))
    if args.live:
        res = asyncio.run(live())
        path = RESULTS / f"live_{time.strftime('%Y%m%d_%H%M')}.json"
        path.write_text(json.dumps(res, indent=2, default=str))
        print(f"Live results written to {path}")


if __name__ == "__main__":
    main()
