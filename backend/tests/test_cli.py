"""CLI turn loop tests, using a fake client."""

from contextlib import nullcontext
from types import SimpleNamespace as NS

import pytest

from backend import sdlc_agents


def message(value):
    return NS(type="agent.message", content=[NS(text=value)])


def idle(reason="end_turn"):
    return NS(type="session.status_idle", stop_reason=NS(type=reason))


def fake_client(events, calls):
    def stream(session_id):
        calls.append("stream")
        return nullcontext(iter(events))

    def send(session_id, events):
        calls.append("send")

    return NS(beta=NS(sessions=NS(events=NS(stream=stream, send=send))))


def run(events):
    calls = []
    sdlc_agents.run_turn("sesn_1", "hi", client=fake_client(events, calls))
    return calls


def test_opens_the_stream_before_sending(capsys):
    assert run([message("hello"), idle()]) == ["stream", "send"]
    assert "hello" in capsys.readouterr().out


def test_waits_for_open_workflow_runs(capsys):
    run([
        NS(type="workflow_run.created", workflow_run_id="wrun_1"),
        idle(),
        message("after first idle"),
        NS(type="workflow_run.status_ended", workflow_run_id="wrun_1"),
        idle(),
        message("never read"),
    ])
    out = capsys.readouterr().out
    assert "after first idle" in out
    assert "never read" not in out


@pytest.mark.parametrize("reason", ["requires_action", "retries_exhausted", "budget_reached"])
def test_reports_an_early_stop(capsys, reason):
    run([idle(reason), message("never read")])
    out = capsys.readouterr().out
    assert reason in out
    assert "never read" not in out
