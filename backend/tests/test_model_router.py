"""Multi-model routing, fallback, quotas, health (spec §29.2). Uses a scripted fake backend."""
import pytest

from app.ai.errors import AllModelsFailed, LLMError, classify
from app.ai.model_router import CallContext, CallSpec, RunBudget
from app.ai.model_registry import describe_model
from app.core.settings import UserSettings
from app.prompt_engine.schemas import QuestionClassification

from tests.conftest import Clock, make_router
from tests.fakes import APIErr, FakeBackend, FakeModel

PER_MODEL_429 = APIErr(429, "You exceeded your current quota. Quota exceeded for metric: "
                            "generativelanguage.googleapis.com/generate_content_free_tier_requests, limit: 10, "
                            "model: gemini-2.5-flash-lite. Please retry in 33.5s.", "RESOURCE_EXHAUSTED",
                       {"error": {"details": [{"violations": [{"quotaId": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"}]},
                                              {"retryDelay": "33s"}]}})
PROJECT_DAILY_429 = APIErr(429, "Quota exceeded: requests per day for this project", "RESOURCE_EXHAUSTED",
                           {"violations": [{"quotaId": "GenerateRequestsPerDayPerProject"}]})
PROJECT_MINUTE_429 = APIErr(429, "Quota exceeded for requests per minute for project. Please retry in 5s.", "RESOURCE_EXHAUSTED",
                            {"violations": [{"quotaId": "GenerateRequestsPerMinutePerProject"}]})


def spec(task="classification", stage="classify", requires=None, grounding=False):
    return CallSpec(task=task, stage=stage, prompt_id="classify_question", prompt_version=2, system="sys",
                    prompt="Question: test", max_output_tokens=200, requires=requires or ["structured_output"],
                    grounding=grounding)


def ctx(n=6):
    return CallContext(run_id="r1", budget=RunBudget(n))


async def call(router, sp=None, c=None):
    return await router.generate_structured(sp or spec(), QuestionClassification, c or ctx())


# ----------------------------------------------------------- registry basics
def test_discovery_filters_non_text_models(db):
    r = make_router(db, FakeBackend())
    ids = set(r.registry.models)
    assert ids == {"gemini-2.5-flash-lite", "gemini-2.5-flash", "gemini-2.5-pro"}


def test_zero_cost_excludes_paid_pro(db):
    r = make_router(db, FakeBackend())
    elig = [m.id for m in r.registry.eligible(zero_cost=True)]
    assert "gemini-2.5-pro" not in elig and "gemini-2.5-flash" in elig
    assert "gemini-2.5-pro" in [m.id for m in r.registry.eligible(zero_cost=False)]


def test_task_preferences_pick_cheapest_first(db):
    r = make_router(db, FakeBackend())
    assert r.candidates_for(spec())[0].id == "gemini-2.5-flash-lite"
    assert r.candidates_for(spec(task="synthesis_quick", stage="synthesize"))[0].id == "gemini-2.5-flash"


def test_stable_ranked_above_preview(db):
    models = [FakeModel("models/gemini-3-flash-preview"), FakeModel("models/gemini-2.5-flash")]
    r = make_router(db, FakeBackend(models=models))
    assert [m.id for m in r.candidates_for(spec(task="synthesis_quick"))][:2] == ["gemini-2.5-flash", "gemini-3-flash-preview"]


def test_describe_model_rules():
    assert describe_model("gemini-2.5-flash-lite").category == "lite"
    assert describe_model("models/gemini-3.1-pro-preview").category == "pro"
    assert describe_model("gemini-2.5-flash-image") is None
    assert describe_model("gemini-flash-latest") is None
    assert describe_model("gemini-2.0-flash-exp") is None


# ------------------------------------------------------------- happy path
async def test_primary_success(db):
    b = FakeBackend()
    r = make_router(db, b)
    result, model = await call(r)
    assert model == "gemini-2.5-flash-lite"
    assert result.primary_category == "general"
    assert db.requests_today() == 1


# ----------------------------------------------------------------- fallback
async def test_model_specific_rate_limit_falls_back(db):
    b = FakeBackend(failures={"gemini-2.5-flash-lite": [PER_MODEL_429]})
    r = make_router(db, b)
    c = ctx()
    _, model = await call(r, c=c)
    assert model == "gemini-2.5-flash"
    assert any(e["event"] == "model_fallback" for e in c.route_log)
    assert r.health.snapshot()["gemini-2.5-flash-lite"]["status"] == "cooldown"
    assert c.budget.used == 2          # the failed attempt counts against the budget


async def test_overloaded_503_falls_back(db):
    b = FakeBackend(failures={"gemini-2.5-flash-lite": [APIErr(503, "The model is overloaded.", "UNAVAILABLE")]})
    _, model = await call(make_router(db, b))
    assert model == "gemini-2.5-flash"


async def test_transient_server_error_retries_same_model_first(db):
    b = FakeBackend(failures={"gemini-2.5-flash-lite": [APIErr(500, "Internal error", "INTERNAL")]})
    _, model = await call(make_router(db, b))
    assert model == "gemini-2.5-flash-lite"
    assert [c.model for c in b.calls] == ["gemini-2.5-flash-lite", "gemini-2.5-flash-lite"]


async def test_project_daily_quota_stops_without_switching(db):
    b = FakeBackend(failures={"gemini-2.5-flash-lite": [PROJECT_DAILY_429]})
    with pytest.raises(LLMError) as ei:
        await call(make_router(db, b))
    assert ei.value.kind == "quota_project"
    assert [c.model for c in b.calls] == ["gemini-2.5-flash-lite"]   # no circumvention


async def test_project_per_minute_limit_waits_and_retries_same_model(db):
    b = FakeBackend(failures={"gemini-2.5-flash-lite": [PROJECT_MINUTE_429]})
    c = ctx()
    _, model = await call(make_router(db, b), c=c)
    assert model == "gemini-2.5-flash-lite"
    assert [x.model for x in b.calls] == ["gemini-2.5-flash-lite", "gemini-2.5-flash-lite"]
    assert any(e["event"] == "rate_limited" for e in c.route_log)


async def test_invalid_api_key_is_fatal(db):
    b = FakeBackend(failures={"gemini-2.5-flash-lite": [APIErr(400, "API key not valid. Please pass a valid API key.", "INVALID_ARGUMENT")]})
    with pytest.raises(LLMError) as ei:
        await call(make_router(db, b))
    assert ei.value.kind == "auth"
    assert len(b.calls) == 1


async def test_deprecated_model_marked_unavailable(db):
    b = FakeBackend(failures={"gemini-2.5-flash-lite": [APIErr(404, "models/gemini-2.5-flash-lite is not found", "NOT_FOUND")]})
    r = make_router(db, b)
    _, model = await call(r)
    assert model == "gemini-2.5-flash"
    assert r.registry.get("gemini-2.5-flash-lite").available is False
    _, model2 = await call(r)
    assert model2 == "gemini-2.5-flash"       # never retried


async def test_zero_free_allowance_marks_billing_required(db):
    b = FakeBackend(failures={"gemini-2.5-flash-lite": [APIErr(429, "Quota exceeded for metric free_tier_requests, limit: 0, model: x", "RESOURCE_EXHAUSTED")]})
    r = make_router(db, b)
    _, model = await call(r)
    assert model == "gemini-2.5-flash"
    assert r.registry.get("gemini-2.5-flash-lite").billing_required


async def test_incompatible_models_are_not_used_for_grounding(db):
    models = [FakeModel("models/gemini-2.5-flash-lite"), FakeModel("models/gemini-2.5-flash")]
    r = make_router(db, FakeBackend(models=models))
    r.registry.models["gemini-2.5-flash-lite"].capabilities = ["structured_output", "streaming"]
    cands = [m.id for m in r.candidates_for(spec(task="grounded_search", grounding=True))]
    assert cands == ["gemini-2.5-flash"]


async def test_invalid_structured_output_triggers_fallback(db):
    calls = {"n": 0}

    def responder(req):
        calls["n"] += 1
        return "not json at all" if req.model == "gemini-2.5-flash-lite" else '{"primary_category":"career","confidence":0.9}'

    b = FakeBackend(responder=responder)
    result, model = await call(make_router(db, b))
    assert model == "gemini-2.5-flash" and result.primary_category == "career"
    rows = db.query("SELECT error_kind FROM usage WHERE success=0")
    assert rows[0]["error_kind"] == "invalid_output"


async def test_context_length_moves_to_larger_model(db):
    models = [FakeModel("models/gemini-2.5-flash-lite", input_token_limit=1000), FakeModel("models/gemini-2.5-flash")]
    b = FakeBackend(models=models, failures={"gemini-2.5-flash-lite": [APIErr(400, "The input token count exceeds the maximum number of tokens allowed", "INVALID_ARGUMENT")]})
    sp = spec()
    sp.prompt = "x " * 3000
    _, model = await call(make_router(db, b), sp)
    assert model == "gemini-2.5-flash"


async def test_cooldown_and_recovery(db):
    clock = Clock()
    b = FakeBackend(failures={"gemini-2.5-flash-lite": [PER_MODEL_429]})
    r = make_router(db, b, clock=clock)
    await call(r)
    assert not r.health.is_available("gemini-2.5-flash-lite")
    clock.t += 3600
    assert r.health.is_available("gemini-2.5-flash-lite")
    _, model = await call(r)
    assert model == "gemini-2.5-flash-lite"


async def test_retry_budget_exhaustion(db):
    err = lambda: APIErr(503, "overloaded", "UNAVAILABLE")  # noqa: E731
    b = FakeBackend(failures={"gemini-2.5-flash-lite": [err()], "gemini-2.5-flash": [err()]})
    c = ctx(n=2)
    with pytest.raises((LLMError, AllModelsFailed)):
        await call(make_router(db, b), c=c)
    assert c.budget.used == 2


async def test_all_models_unavailable(db):
    e = lambda: APIErr(503, "overloaded", "UNAVAILABLE")  # noqa: E731
    b = FakeBackend(failures={"gemini-2.5-flash-lite": [e()], "gemini-2.5-flash": [e()]})
    with pytest.raises(AllModelsFailed) as ei:
        await call(make_router(db, b))
    assert "failed" in str(ei.value)


async def test_daily_local_budget_blocks_requests(db):
    s = UserSettings(daily_request_budget=1)
    r = make_router(db, FakeBackend(), settings=s)
    await call(r)
    with pytest.raises(LLMError) as ei:
        await call(r)
    assert ei.value.kind == "budget"


async def test_streaming_interruption_resets_and_falls_back(db):
    b = FakeBackend(stream_fail_after={"gemini-2.5-flash": 1}, responder=lambda req: "A" * 200)
    r = make_router(db, b)
    deltas, resets = [], []

    async def on_delta(d):
        deltas.append(d)

    async def on_reset(reason):
        resets.append(reason)
        deltas.clear()

    sp = spec(task="synthesis_quick", stage="synthesize", requires=["streaming"])
    text, model = await r.stream_text(sp, ctx(), on_delta, on_reset)
    assert resets, "partial answer must be discarded before the answer is regenerated"
    assert model == "gemini-2.5-flash"           # transient stream error: same model regenerates from scratch
    assert len(b.calls) == 2
    assert "".join(deltas) == text == "A" * 200


async def test_manual_preferred_model(db):
    s = UserSettings(auto_model_selection=False, preferred_model="gemini-2.5-flash")
    r = make_router(db, FakeBackend(), settings=s)
    _, model = await call(r)
    assert model == "gemini-2.5-flash"


async def test_disabled_models_respected(db):
    s = UserSettings(disabled_models=["gemini-2.5-flash-lite"])
    _, model = await call(make_router(db, FakeBackend(), settings=s))
    assert model == "gemini-2.5-flash"


def test_error_classification_table():
    assert classify(PER_MODEL_429).kind == "rate_limit"
    assert classify(PROJECT_DAILY_429).kind == "quota_project"
    assert classify(PROJECT_MINUTE_429).kind == "rate_limit_project"
    assert classify(APIErr(503, "overloaded")).kind == "overloaded"
    assert classify(APIErr(401, "unauthenticated")).kind == "auth"
    assert classify(APIErr(404, "model not found")).kind == "unavailable"
    assert classify(APIErr(500, "internal")).kind == "server"
    assert classify(TimeoutError("deadline exceeded")).kind == "timeout"
    assert classify(PER_MODEL_429).retry_after >= 33
