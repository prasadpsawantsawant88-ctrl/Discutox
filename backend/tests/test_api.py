"""HTTP API tests (FIXTURE backend; no network)."""
import json

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client(state_factory):
    st = state_factory()
    st.check_searxng = _no_searx          # type: ignore[assignment]
    app = create_app(st)
    with TestClient(app, base_url="http://127.0.0.1") as c:
        c.state = st
        yield c


async def _no_searx():
    return False


def sse_events(resp):
    out = []
    for line in resp.text.splitlines():
        if line.startswith("data: "):
            out.append(json.loads(line[6:]))
    return out


def test_health_and_config(client):
    assert client.get("/api/health").json()["ok"]
    cfg = client.get("/api/config").json()
    assert cfg["zero_cost_mode"] is True and cfg["platforms"]


def test_research_stream_and_history(client):
    r = client.post("/api/research", json={"question": "Is Power BI still worth learning in the age of AI?"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    events = sse_events(r)
    meta = events[0]["value"]
    assert any(e["type"] == "TEXT_MESSAGE_CONTENT" for e in events)
    assert events[-1]["type"] == "RUN_FINISHED"
    cid = meta["conversationId"]
    conv = client.get(f"/api/conversations/{cid}").json()
    assert [m["role"] for m in conv["messages"]] == ["user", "assistant"]
    assert conv["messages"][1]["meta"]["citations"]
    # search, rename, pin, export
    assert client.get("/api/conversations", params={"q": "Power BI"}).json()
    assert client.patch(f"/api/conversations/{cid}", json={"title": "Renamed", "pinned": True}).json()["pinned"] == 1
    md = client.get(f"/api/conversations/{cid}/export", params={"format": "md"}).text
    assert "**Sources**" in md and "https://" in md
    csv = client.get(f"/api/conversations/{cid}/export", params={"format": "csv"}).text
    assert csv.splitlines()[0].startswith("id,title,url")
    js = client.get(f"/api/conversations/{cid}/export", params={"format": "json"}).json()
    assert js["evidence"]
    assert client.delete(f"/api/conversations/{cid}").json()["deleted"]
    assert client.get(f"/api/conversations/{cid}").status_code == 404


def test_settings_roundtrip_and_validation(client):
    r = client.put("/api/settings", json={"default_depth": "deep", "daily_request_budget": 50, "nonsense": 1})
    assert r.json()["settings"]["default_depth"] == "deep"
    assert client.put("/api/settings", json={"searxng_url": "file:///etc"}).status_code == 422
    assert client.put("/api/settings/api-key", json={"api_key": "short"}).status_code == 422


def test_cross_origin_post_blocked(client):
    r = client.post("/api/settings/api-key", json={"api_key": "x" * 39}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


def test_untrusted_host_blocked(client):
    r = client.get("/api/health", headers={"Host": "attacker.example"})
    assert r.status_code == 400


def test_usage_models_prompts(client):
    client.post("/api/research", json={"question": "Is Power BI still worth learning in the age of AI?"})
    u = client.get("/api/usage").json()
    assert u["today_total"] >= 2 and u["by_model"]
    m = client.get("/api/models").json()
    assert any(x["id"] == "gemini-2.5-pro" and not x["eligible"] for x in m["models"])
    p = client.get("/api/prompts").json()
    assert p["prompts"] and p["stats"]


def test_input_validation(client):
    assert client.post("/api/research", json={"question": ""}).status_code == 422
    assert client.post("/api/research", json={"question": "x", "depth": "infinite"}).status_code == 422
    assert client.post("/api/research", json={"question": "x", "conversation_id": "nope"}).status_code == 404
