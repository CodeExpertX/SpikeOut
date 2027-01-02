"""A brain on Linux knows it is on Linux.

The AppImage's brain and a source install both run here. It used to call
itself macOS on every host that is not Windows, so on Linux the planner was
told it was on a Mac and wrote cmd shortcuts (Ctrl is the command key on a
Linux PC), the Live-mode prompt said "Mac", and doctor and the capture line
labelled mss's pixels as points.
"""

from __future__ import annotations

import sys

import pytest

from spikeout import platforms
from spikeout.brain import prompt
from spikeout.live.agent import live_prompt


@pytest.mark.parametrize(
    ("uname", "expected"),
    [("linux", "linux"), ("linux2", "linux"), ("win32", "windows"), ("darwin", "macos")],
)
def test_the_brain_names_the_os_it_runs_on(monkeypatch, uname, expected):
    monkeypatch.setattr(platforms.sys, "platform", uname)
    assert platforms.local_platform() == expected
    # A client that names its platform still wins.
    assert platforms.resolve_platform("windows") == "windows"


def test_a_linux_brain_planner_writes_ctrl_not_cmd():
    linux = prompt.system_prompt(platform="linux")
    assert "ctrl" in linux
    assert "cmd+space" not in linux and "cmd+l" not in linux
    mac = prompt.system_prompt(platform="macos")
    assert "cmd+space" in mac or "cmd+l" in mac


@pytest.mark.parametrize(("host", "unit"), [("linux", "px"), ("windows", "px"), ("macos", "pt")])
def test_the_capture_size_is_labelled_in_the_brain_s_own_unit(monkeypatch, host, unit):
    from spikeout.types import DisplayGeometry, Frame

    monkeypatch.setattr(prompt, "local_platform", lambda: host)
    frame = Frame(b"\xff\xd8jpeg", 640, 400, 1.0, display=DisplayGeometry(1, 0, 0, 1280, 800, scale=1.0))
    text = prompt.build_context(task="hi", frame=frame, turn=1, max_turns=3, held="", confirmed=[], feedback=[])
    line = next(ln for ln in text.splitlines() if ln.startswith("Screenshot:"))
    assert f"1280x800 {unit}" in line


def test_live_mode_names_the_user_s_computer_and_its_command_key():
    assert "on the user's Linux PC." in live_prompt("linux")
    assert "press ctrl+a" in live_prompt("linux")
    assert "on the user's Windows PC." in live_prompt("windows")
    assert "press ctrl+a" in live_prompt("windows")
    assert "on the user's Mac." in live_prompt("macos")
    assert "press cmd+a" in live_prompt("macos")


def test_no_platform_means_the_brain_s_own():
    own = platforms.local_platform()
    assert live_prompt(None) == live_prompt(own)
    assert ("Linux PC" in live_prompt(None)) == (sys.platform.startswith("linux"))


def test_live_input_on_linux_says_what_to_use_instead(monkeypatch):
    """`spikeout run --live` on Linux used to die with "No module named
    'Quartz'" on its first turn: this process has no Linux input backend."""
    from spikeout.act import backend

    monkeypatch.setattr(backend.sys, "platform", "linux")
    with pytest.raises(backend.InputUnavailable, match="use the AppImage"):
        backend.live_backend()
    # Dry-run needs nothing and keeps working.
    assert isinstance(backend.make_input_backend(False), backend.DryRunBackend)


def test_linux_doctor_rows_name_linux_needs(monkeypatch):
    """doctor printed the macOS rows on Linux: Quartz, Accessibility and a
    System Settings page that does not exist here."""
    from spikeout import cli
    from spikeout.capture import displays

    monkeypatch.setattr(
        displays,
        "list_displays",
        lambda: [displays.DisplayGeometry(0, 0, 0, 1920, 1080, scale=1.0)],
    )
    rows = cli._perm_checks_linux()
    names = [name for name, _status, _why in rows]
    assert names == ["Screen capture", "Input injection", "Microphone"]
    assert rows[0][1] == "ok" and "1 display" in rows[0][2]
    assert "AppImage" in rows[1][2]
    assert not any("Quartz" in row[2] or "System Settings" in row[2] for row in rows)


def test_linux_doctor_says_when_the_screen_cannot_be_read(monkeypatch):
    from spikeout import cli
    from spikeout.capture import displays

    def no_x():
        raise RuntimeError("Library libxcb-randr.so not found")

    monkeypatch.setattr(displays, "list_displays", no_x)
    rows = cli._perm_checks_linux()
    assert rows[0][1].startswith("ERROR")
    assert "X11" in rows[0][2]
