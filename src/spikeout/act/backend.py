"""Choose the OS input backend: dry-run records events, live posts them."""

from __future__ import annotations

import sys

from .quartz import DryRunBackend


class InputUnavailable(RuntimeError):
    """Live input cannot be posted from this process on this platform."""


def live_backend():
    if sys.platform == "win32":
        from .windows import WindowsBackend

        return WindowsBackend()
    if sys.platform.startswith("linux"):
        # The Linux client injects through X11/Portal itself; this process has
        # only Quartz and Win32 backends, so --live used to die with
        # "No module named 'Quartz'" on the first turn.
        raise InputUnavailable(
            "live input is not implemented for Linux in this CLI (it posts Quartz events on macOS "
            "and SendInput on Windows): use the AppImage, whose client injects input itself, or "
            "run without --live"
        )
    from .quartz import QuartzBackend

    return QuartzBackend()


def make_input_backend(live: bool):
    return live_backend() if live else DryRunBackend()
