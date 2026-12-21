"""The two Live tools added for screen reading and waiting.

`check` answers yes/no, and `act` runs one line at a time; neither can say what
an element holds or wait for a page to arrive. `read` and `waitfor` do, and
both are read-only: neither posts an event or takes a turn.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from spikeout.capture.ring import FrameRing
from spikeout.clock import SessionClock
from spikeout.elements import ElementTable
from spikeout.live.agent import LIVE_PROMPT, WAITFOR_INTERVAL_S, WAITFOR_MAX_S, TOOLS, LiveAgent, element_at
from spikeout.live.base import LiveEvent
from spikeout.live.fake import FakeLiveBackend
from spikeout.types import Frame


class Answers:
    """A decider that answers with the probabilities it is given, in order."""

    def __init__(self, said, raises=False):
        self.said = list(said)
        self.raises = raises
        self.calls = 0

    async def decide(self, questions, images=None):
        self.calls += 1
        p = self.said[min(self.calls, len(self.said)) - 1]
        return [SimpleNamespace(probability=p)]


class Found:
    def __init__(self, x=100, y=50, label="Email", via="ax", role="textfield"):
        self.x, self.y, self.label, self.via, self.role = x, y, label, via, role


class Resolver:
    def __init__(self, found=None, table=None):
        self.found = found
        self.elements = SimpleNamespace(latest=table)

    async def find(self, target, wait_s=None):
        return self.found


def table_with(*els):
    elements = {
        i: {"role": role, "x": x, "y": y, "w": w, "h": h, **extra} for i, (role, x, y, w, h, extra) in enumerate(els, 1)
    }
    return ElementTable("t1", 1, 1280, 800, elements)


def agent(decider=None, resolver=None, frame=True) -> LiveAgent:
    ring = FrameRing()
    if frame:
        ring.push(Frame(b"", 1280, 800, 0.0))
    session = SimpleNamespace(ring=ring, clock=SessionClock())
    return LiveAgent(session, FakeLiveBackend(), resolver, decider)


# --- the model is told the tools exist ---------------------------------------
def test_both_tools_are_declared_with_their_arguments():
    tools = {t.name: t for t in TOOLS}
    assert {"waitfor", "read"} <= set(tools)
    assert tools["waitfor"].parameters["required"] == ["question"]
    assert "timeout_s" in tools["waitfor"].parameters["properties"]
    assert tools["read"].parameters["required"] == ["target"]


def test_the_prompt_names_both_tools():
    assert "waitfor(question, timeout_s)" in LIVE_PROMPT
    assert 'read("target")' in LIVE_PROMPT


def test_the_dispatch_map_sends_both_tools_to_their_handlers():
    backend = FakeLiveBackend()
    a = LiveAgent(SimpleNamespace(ring=FrameRing(), clock=SessionClock()), backend, Resolver(None), Answers([0.9]))
    a.s.ring.push(Frame(b"", 1280, 800, 0.0))
    asyncio.run(a._tool(LiveEvent(kind="tool_call", name="read", args={"target": "the total"}, call_id="c1")))
    asyncio.run(
        a._tool(
            LiveEvent(kind="tool_call", name="waitfor", args={"question": "Is it done?", "timeout_s": 1}, call_id="c2")
        )
    )
    sent = dict((name, result) for name, result in backend.results)
    assert sent["read"] == {"ok": True, "found": False, "target": "the total"}
    assert sent["waitfor"]["ok"] is True
    assert [t["tool"] for t in a.trace[-2:]] == ["read", "waitfor"]


# --- waitfor -----------------------------------------------------------------
def test_waitfor_returns_yes_as_soon_as_the_screen_says_so(monkeypatch):
    monkeypatch.setattr("spikeout.live.agent.WAITFOR_INTERVAL_S", 0)
    decider = Answers([0.1, 0.2, 0.8])
    out = asyncio.run(agent(decider).tool_waitfor("Is the list showing?", timeout_s=5))
    assert out == {"ok": True, "answer": "yes", "checks": 3, "probability": 0.8}
    assert decider.calls == 3


def test_waitfor_gives_up_and_says_how_long_it_waited(monkeypatch):
    monkeypatch.setattr("spikeout.live.agent.WAITFOR_INTERVAL_S", 0)
    monkeypatch.setattr("spikeout.live.agent.WAITFOR_MAX_S", 0.05)
    decider = Answers([0.1])
    out = asyncio.run(agent(decider).tool_waitfor("Is the list showing?", timeout_s=0.05))
    assert out["ok"] is False and out["answer"] == "no"
    assert out["checks"] >= 1
    assert out["error"] == "waited 0.05s and it is still not yes: Is the list showing?"


def test_waitfor_needs_a_question():
    out = asyncio.run(agent(Answers([0.9])).tool_waitfor("   "))
    assert out["ok"] is False and "waitfor needs a question" in out["error"]


@pytest.mark.parametrize("bad", ["soon", None, [], {}])
def test_waitfor_rejects_a_timeout_that_is_not_seconds(bad):
    out = asyncio.run(agent(Answers([0.9])).tool_waitfor("Is it done?", timeout_s=bad))
    assert out["ok"] is False and "timeout_s must be a number of seconds" in out["error"]


@pytest.mark.parametrize("bad", [0, -3])
def test_waitfor_rejects_a_timeout_that_is_not_positive(bad):
    out = asyncio.run(agent(Answers([0.9])).tool_waitfor("Is it done?", timeout_s=bad))
    assert out["ok"] is False and "more than 0 seconds" in out["error"]


def test_waitfor_without_a_frame_says_so_instead_of_inventing_an_answer():
    out = asyncio.run(agent(Answers([0.9]), frame=False).tool_waitfor("Is it done?"))
    assert out["ok"] is False and out["error"] == "no screen frame"


def test_waitfor_without_the_verifier_says_so():
    out = asyncio.run(agent(None).tool_waitfor("Is it done?"))
    assert out["ok"] is False and "screen verifier" in out["error"]


def test_a_long_wait_is_capped_so_one_call_cannot_hold_the_agent(monkeypatch):
    monkeypatch.setattr("spikeout.live.agent.WAITFOR_MAX_S", 0.02)
    out = asyncio.run(agent(Answers([0.0])).tool_waitfor("Is it done?", timeout_s=9999))
    assert out["ok"] is False
    assert "waited 0.02s" in out["error"], "the cap is what it waited, not what it was asked"


def test_the_interval_and_the_cap_are_sane():
    assert 0 < WAITFOR_INTERVAL_S <= 2
    assert 5 <= WAITFOR_MAX_S <= 300


# --- read --------------------------------------------------------------------
def test_read_returns_the_value_of_the_smallest_element_at_the_point():
    window = ("window", 0, 0, 1280, 800, {"title": "Inbox"})
    field = ("textfield", 60, 30, 400, 40, {"label": "Email", "value": "jevs@example.com"})
    a = agent(Answers([0.9]), Resolver(Found(x=100, y=50), table_with(window, field)))
    out = asyncio.run(a.tool_read("the email field"))
    assert out == {
        "ok": True,
        "found": True,
        "role": "textfield",
        "label": "Email",
        "value": "jevs@example.com",
        "enabled": True,
    }


def test_read_falls_back_to_the_locator_when_no_element_covers_the_point():
    a = agent(
        Answers([0.9]),
        Resolver(Found(x=900, y=700, label="Chart", role="image"), table_with(("window", 0, 0, 100, 100, {}))),
    )
    out = asyncio.run(a.tool_read("the chart"))
    assert out == {"ok": True, "found": True, "role": "image", "label": "Chart", "via": "ax"}


def test_read_says_when_the_target_is_not_on_screen():
    out = asyncio.run(agent(Answers([0.9]), Resolver(None)).tool_read("the total"))
    assert out == {"ok": True, "found": False, "target": "the total"}


def test_read_needs_a_target_and_a_client():
    a = agent(Answers([0.9]), Resolver(Found()))
    assert "read needs an element to read" in asyncio.run(a.tool_read(" "))["error"]
    assert "read needs the app client" in asyncio.run(agent(Answers([0.9]), None).tool_read("the total"))["error"]


def test_read_marks_a_disabled_element_and_trims_a_long_value():
    field = ("textfield", 10, 10, 100, 40, {"label": "Search", "value": "x" * 900, "enabled": False})
    a = agent(Answers([0.9]), Resolver(Found(x=20, y=20), table_with(field)))
    out = asyncio.run(a.tool_read("the search field"))
    assert out["enabled"] is False and len(out["value"]) == 500


def test_element_at_picks_the_field_inside_the_window():
    window = ("window", 0, 0, 600, 400, {})
    button = ("button", 20, 20, 80, 40, {"label": "Send"})
    t = table_with(window, button)
    assert element_at(t, 30, 30)["role"] == "button"
    assert element_at(t, 500, 300)["role"] == "window"
    assert element_at(None, 1, 1) is None
    assert element_at(t, 2000, 2000) is None
