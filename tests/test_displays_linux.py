"""Linux displays: mss's monitors, and no pointer position to ask for.

The brain on Linux reads the screen through mss, which reports the X server's
monitors and nothing about the pointer. `spikeout run` and `doctor` used to
reach for Quartz on every platform that is not Windows, so on Linux they
stopped at "capture unavailable: No module named 'Quartz'" (or listed no
display at all) although mss was installed and could have handled it.
"""

from __future__ import annotations

import sys
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from spikeout.capture import backends, displays
from spikeout.capture.displays import CursorUnavailable

MONITORS = [
    {"left": 0, "top": 0, "width": 3200, "height": 1080},  # mss's union of both
    {"left": 1920, "top": 0, "width": 1280, "height": 1024},  # the right-hand one
    {"left": 0, "top": 0, "width": 1920, "height": 1080},  # holds the origin: main
]


@pytest.fixture()
def linux(monkeypatch):
    """The Linux branch, with mss reporting MONITORS and no real X server."""
    import mss

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(mss, "MSS", lambda: nullcontext(SimpleNamespace(monitors=MONITORS)))
    return mss


def test_linux_displays_are_mss_monitors_with_the_main_one_first(linux):
    found = displays.list_displays()

    # mss has no ids: they are numbered the way --display counts them.
    assert [d.display_id for d in found] == [0, 1]
    main = found[0]
    assert main.is_main and (main.x, main.y) == (0.0, 0.0)
    assert (main.width_pt, main.height_pt, main.scale) == (1920.0, 1080.0, 1.0)
    assert [(d.x, d.y, d.width_pt) for d in found[1:]] == [(1920.0, 0.0, 1280.0)]
    # mss's monitor 0 is the union of the others: never a display of its own.
    assert all(d.width_pt != 3200.0 for d in found)


def test_linux_pick_display_without_a_cursor_is_the_main_display(linux):
    assert displays.pick_display(0).is_main
    assert displays.pick_display(1).is_main
    assert (displays.pick_display(2).x, displays.pick_display(2).width_pt) == (1920.0, 1280.0)
    # Past the last display, the last one is meant, as on macOS and Windows.
    assert displays.pick_display(9).width_pt == 1280.0


def test_cursor_position_says_what_linux_offers_instead(linux):
    with pytest.raises(CursorUnavailable, match=r"--display N"):
        displays.cursor_position()
    assert issubclass(CursorUnavailable, RuntimeError)


def test_linux_capture_never_tries_screencapturekit(linux):
    assert isinstance(backends.make_backend("auto"), backends.MSSBackend)
    assert isinstance(backends.make_backend("mss"), backends.MSSBackend)
    with pytest.raises(backends.CaptureError, match="macOS-only"):
        backends.make_backend("sck")


def test_linux_excluding_an_app_says_macos_is_needed(linux):
    with pytest.raises(backends.CaptureError, match="--exclude-app requires macOS. Linux"):
        backends.make_backend("auto", exclude_bundle_ids=["com.example.app"])


def test_windows_messages_still_name_windows(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    with pytest.raises(backends.CaptureError, match=r"macOS-only; use --capture-backend mss"):
        backends.make_backend("sck")
    with pytest.raises(backends.CaptureError, match="--exclude-app requires macOS. Windows"):
        backends.make_backend("auto", exclude_bundle_ids=["com.example.app"])
