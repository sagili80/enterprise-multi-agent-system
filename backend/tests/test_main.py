"""API tests. They use a fake client, so they need no API key and cost nothing."""

import json
from types import SimpleNamespace as NS

import pytest
from fastapi.testclient import TestClient

from backend import main

END_TURN = NS(type="end_turn")


def text(value):
    return [NS(type="text", text=value)]


def thread(kind, **extra):
    return NS(type=kind, agent_name="coding_agent", session_thread_id="t1", **extra)


HAPPY_PATH = [
    NS(type="user.message"),
    NS(type="session.status_running"),
    thread("session.thread_created"),
    NS(type="agent.thread_message_sent", to_agent_name="coding_agent", content=text("write it")),
    thread("session.thread_status_running"),
    NS(type="agent.thread_message_received", from_agent_name="coding_agent", content=text("def f(): pass")),
    thread("session.thread_status_idle", stop_reason=END_TURN),
    NS(type="agent.message", content=text("Done.")),
    NS(type="session.status_idle", stop_reason=END_TURN),
]


class FakeStream:
    def __init__(self, events):
        self.events = events

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def __aiter__(self):
        for event in self.events:
            yield event


class FakeEvents:
    def __init__(self, events):
        self.events = events
        self.sent = []

    async def stream(self, session_id):
        return FakeStream(self.events)

    async def send(self, session_id, events):
        self.sent.extend(events)


@pytest.fixture
def api(monkeypatch):
    main._sessions.clear()
    main._busy.clear()

    async def fake_new_session():
        main._sessions.add("sesn_1")
        return "sesn_1"

    monkeypatch.setattr(main, "new_session", fake_new_session)

    def build(events):
        fake = FakeEvents(events)
        client = NS(beta=NS(sessions=NS(events=fake)))
        monkeypatch.setattr(main, "get_async_client", lambda: client)
        return TestClient(main.app), fake

    return build


def run(client, **body):
    response = client.post("/run", json={"prompt": "Write f", **body})
    assert response.status_code == 200
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def test_streams_status_and_reports(api):
    client, fake = api(HAPPY_PATH)
    messages = run(client)

    assert [m["status"] for m in messages if m["type"] == "agent_status"] == ["delegated", "running", "done"]
    assert {"type": "report", "agent": "coding_agent", "text": "def f(): pass"} in messages
    assert messages[-1] == {"type": "done"}
    assert [e["type"] for e in fake.sent] == ["user.message"]
    assert not main._busy


def test_follow_up_reuses_the_session(api):
    client, _ = api(HAPPY_PATH)
    run(client)
    assert run(client, session_id="sesn_1")[-1] == {"type": "done"}


def test_stale_idle_does_not_end_the_run(api):
    client, _ = api([NS(type="session.status_idle", stop_reason=END_TURN), *HAPPY_PATH])
    assert any(m["type"] == "report" for m in run(client))


def test_early_stop_is_an_error_and_interrupts(api):
    client, fake = api([NS(type="user.message"), NS(type="session.status_idle", stop_reason=NS(type="retries_exhausted"))])
    assert run(client)[-1]["type"] == "error"
    assert fake.sent[-1] == {"type": "user.interrupt"}
    assert not main._busy


def test_truncated_stream_is_an_error(api):
    client, _ = api([NS(type="user.message")])
    assert run(client)[-1]["type"] == "error"


def test_rejects_unknown_and_busy_sessions(api):
    client, fake = api(HAPPY_PATH)
    assert "Unknown session" in run(client, session_id="sesn_other")[-1]["message"]
    main._sessions.add("sesn_1")
    main._busy.add("sesn_1")
    assert "already running" in run(client, session_id="sesn_1")[-1]["message"]
    assert "sesn_1" in main._busy  # the rejected request must not release the other run
    assert not fake.sent


@pytest.mark.parametrize("prompt", ["", "   "])
def test_rejects_blank_prompt(api, prompt):
    client, _ = api([])
    assert client.post("/run", json={"prompt": prompt}).status_code == 422


def test_cors_allows_only_the_frontend(api):
    client, _ = api([])
    ask = lambda origin: client.options(
        "/run", headers={"Origin": origin, "Access-Control-Request-Method": "POST"}
    ).headers.get("access-control-allow-origin")
    assert ask("http://localhost:5173") == "http://localhost:5173"
    assert ask("https://evil.example") is None


def test_translates_real_sdk_events():
    from anthropic.types.beta import sessions as s

    event = s.BetaManagedAgentsSessionThreadStatusIdleEvent.model_construct(
        type="session.thread_status_idle",
        agent_name="testing_agent",
        session_thread_id="t9",
        stop_reason=END_TURN,
    )
    assert main.translate(event) == {"type": "agent_status", "agent": "testing_agent", "thread_id": "t9", "status": "done"}
