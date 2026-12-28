import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api.app import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    return TestClient(create_app(db_path=str(tmp_path / "missions.db")))


def gemini_response(data):
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": json.dumps(data)}]}}]})


@pytest.mark.parametrize("recover", [True, False])
def test_gemini_planning_timeout(client, monkeypatch, recover):
    attempts = []

    def post(url, **kwargs):
        attempts.append(kwargs["timeout"])
        if not recover or len(attempts) == 1:
            raise httpx.ReadTimeout("slow response")
        return gemini_response({"tasks": [{"title": "Prepare notes", "kind": "research"}]})

    monkeypatch.setattr(httpx, "post", post)
    result = client.post("/api/civitas/missions", json={
        "objective": "Prepare study notes about the solar system",
        "execution_mode": "model", "provider": "gemini",
    })
    assert result.status_code == 201, result.text
    mission = result.json()["mission"]
    assert len(attempts) == 2
    assert all(30 < seconds <= 45 for seconds in attempts)
    assert mission["status"] == ("draft" if recover else "paused")
    assert mission["requires_mode_switch_confirmation"] is not recover


@pytest.mark.parametrize("live,count", [(False, 2), (True, 3)])
def test_spawn_and_exchange(client, monkeypatch, live, count):
    prompts = []

    def post(url, **kwargs):
        prompt = json.loads(kwargs["json"]["contents"][0]["parts"][0]["text"])
        prompts.append(prompt)
        return gemini_response({"answer": "Hi from " + prompt["agent"]})

    monkeypatch.setattr(httpx, "post", post)
    result = client.post("/api/civitas/missions", json={
        "objective": "spawn three agents to discuss space" if live else "spawn agents and say hi to eachother",
        "execution_mode": "model" if live else "keyless", "provider": "gemini",
        "constraints": {"max_participants": count}, "auto_launch": True,
    })
    assert result.status_code == 201, result.text
    detail = result.json()
    assert detail["mission"]["status"] == "completed", detail["events"][-3:]
    agents = {s["agent_id"] for s in detail["specialists"]}
    assert len(agents) == count
    assert len(detail["assignments"]) == 2 * count
    assert all(a["submission_verified"] for a in detail["assignments"])
    peers = [m for m in detail["inbox_messages"] if m["from_agent_id"] in agents and m["to_agent_id"] in agents]
    assert {(m["from_agent_id"], m["to_agent_id"]) for m in peers} == {
        (a, b) for a in agents for b in agents if a != b
    }
    assert all("hi" in m["summary"].lower() for m in peers)
    if live:
        assert len(prompts) == 2 * count
        for reply in prompts[count:]:
            assert len(reply["handoffs"]) == count - 1
            assert all("Hi from " in text and reply["agent"] not in text for text in reply["handoffs"].values())
    again = client.post("/api/civitas/missions/" + detail["mission"]["mission_id"] + "/launch").json()
    assert len(again["specialists"]) == count
    assert len(again["inbox_messages"]) == len(detail["inbox_messages"])


def test_conversation_participant_limit(client):
    response = client.post("/api/civitas/missions", json={
        "objective": "spawn 4 bots and say hello", "constraints": {"max_participants": 3},
    })
    assert response.status_code == 400
    assert "4" in response.json()["detail"] and "3" in response.json()["detail"]


def test_preview_enforces_limit_before_spawn(client):
    draft = client.post("/api/civitas/missions", json={"objective": "spawn 3 agents to say hello"}).json()
    assert not draft["specialists"]
    url = "/api/civitas/missions/" + draft["mission"]["mission_id"]
    result = client.patch(url + "/plan", json={"constraints": {"max_participants": 2}})
    assert result.status_code == 400
    assert not client.get(url).json()["specialists"]


@pytest.mark.parametrize("configured,expected", [
    ("gemini-2.5-flash", "gemini-2.5-flash"),
    ("gemini-retired", "gemini-flash-lite-latest"),
])
def test_single_available_gemini(client, monkeypatch, configured, expected):
    monkeypatch.setenv("GEMINI_MODEL", configured)

    def get(url, **kwargs):
        names = ["gemini-2.5-flash", "gemini-flash-lite-latest", "gemini-image", "lyria-clip"]
        return httpx.Response(200, request=httpx.Request("GET", url), json={"models": [
            {"name": "models/" + name, "supportedGenerationMethods": ["generateContent"]} for name in names
        ]})

    monkeypatch.setattr(httpx, "get", get)
    report = client.get("/api/civitas/runtime/models?include_api=true").json()
    assert [m["name"] for m in report["models"] if m["provider"] == "gemini"] == [expected]
