"""Display enumeration and cursor position: Quartz on macOS, Win32 on Windows,
mss's monitors on Linux.

Only macOS can also say where the pointer is: mss reads the monitors but not
the pointer, and X11/Wayland offer no portable query without a dependency the
brain does not ship. So on Linux ``cursor_position`` raises
``CursorUnavailable`` and ``pick_display(0)`` (the display under the cursor)
means the main display.
"""

from __future__ import annotations

import sys

from ..types import DisplayGeometry


def _quartz():
    import Quartz  # noqa: N813

    return Quartz


def _list_displays_quartz() -> list[DisplayGeometry]:
    Q = _quartz()
    err, ids, count = Q.CGGetActiveDisplayList(16, None, None)
    if err:
        return []
    main = Q.CGMainDisplayID()
    out = []
    for did in list(ids)[:count]:
        b = Q.CGDisplayBounds(did)
        mode = Q.CGDisplayCopyDisplayMode(did)
        scale = 1.0
        if mode is not None and Q.CGDisplayModeGetWidth(mode):
            scale = Q.CGDisplayModeGetPixelWidth(mode) / Q.CGDisplayModeGetWidth(mode)
        out.append(
            DisplayGeometry(
                display_id=int(did),
                x=float(b.origin.x),
                y=float(b.origin.y),
                width_pt=float(b.size.width),
                height_pt=float(b.size.height),
                scale=float(scale),
                is_main=int(did) == int(main),
            )
        )
    out.sort(key=lambda d: (not d.is_main, d.x, d.y))
    return out


class CursorUnavailable(RuntimeError):
    """The pointer position cannot be read on this platform."""


def _list_displays_mss() -> list[DisplayGeometry]:
    """The X11/Wayland monitors mss reports, as the mss backend grabs them.

    mss gives pixels and no separate point size, so scale is 1 (its rectangles
    are already physical pixels). Its monitor 0 is the union of the others, so
    it is skipped; the monitor that holds the origin is the main one, which is
    what pick_display(0) falls back to.
    """
    import mss

    with mss.MSS() as sct:
        rects = [m for m in sct.monitors[1:] if m["width"] > 0 and m["height"] > 0]
    displays = [
        DisplayGeometry(
            display_id=0,
            x=float(rect["left"]),
            y=float(rect["top"]),
            width_pt=float(rect["width"]),
            height_pt=float(rect["height"]),
            scale=1.0,
            is_main=False,
        )
        for rect in rects
    ]
    main = next(
        (d for d in displays if d.x <= 0 < d.x + d.width_pt and d.y <= 0 < d.y + d.height_pt),
        displays[0] if displays else None,
    )
    if main is not None:
        main.is_main = True
        displays.sort(key=lambda d: (not d.is_main, d.x, d.y))
        # mss has no display ids; number them as --display counts them.
        for i, d in enumerate(displays):
            d.display_id = i
    return displays


def _cursor_position_quartz() -> tuple[float, float]:
    Q = _quartz()
    p = Q.CGEventGetLocation(Q.CGEventCreate(None))
    return float(p.x), float(p.y)


def list_displays() -> list[DisplayGeometry]:
    if sys.platform == "win32":
        from .displays_win import list_displays as _win_list

        return _win_list()
    if sys.platform == "darwin":
        return _list_displays_quartz()
    return _list_displays_mss()


def cursor_position() -> tuple[float, float]:
    if sys.platform == "win32":
        from .displays_win import cursor_position as _win_cursor

        return _win_cursor()
    if sys.platform == "darwin":
        return _cursor_position_quartz()
    raise CursorUnavailable(
        "no pointer position on Linux (the screen is read through mss, which "
        "reports monitors only): pass --display N, or 1 for the main display"
    )


def display_at(x: float, y: float, displays: list[DisplayGeometry] | None = None) -> DisplayGeometry | None:
    for d in displays or list_displays():
        if d.x <= x < d.x + d.width_pt and d.y <= y < d.y + d.height_pt:
            return d
    return None


def pick_display(index: int = 0) -> DisplayGeometry:
    """index 0 = display under the cursor; 1..N = sorted list (main first)."""
    displays = list_displays()
    if not displays:
        raise RuntimeError("no active display: the screen is asleep or locked, wake it and retry")
    if index > 0:
        return displays[min(index, len(displays)) - 1]
    try:
        x, y = cursor_position()
    except CursorUnavailable:
        # Without a pointer, "under the cursor" is the main display.
        return displays[0]
    return display_at(x, y, displays) or displays[0]
