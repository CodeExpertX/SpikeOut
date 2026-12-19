"""Start the brain with Windows.

`spikeout autostart on` writes one per-user value under
``HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run``: the bundled Python
running ``-m spikeout serve``. ``pythonw.exe`` is used when it sits next to the
interpreter, so no console window opens at login, and the brain is already
listening when the first task arrives (a run that finds no brain starts one,
which takes a second or two).

`off` removes the value again and `status` (the default) prints what is set.
Nothing here touches the machine registry, no service is installed and no
administrator rights are needed.

Other systems already do this their own way (the macOS app is a login item and
the Linux client is launched by the desktop), so elsewhere the command explains
that and changes nothing.

The registry module is a parameter so the tests can run on any OS.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Callable

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "SpikeOut"
DEFAULT_PORT = 8765
# What the value says it is, so a user who finds it knows where it came from.
DESCRIPTION = "SpikeOut brain (the tray-free background listener)"

ACTIONS = ("on", "off", "status")


def quote(path: str | Path) -> str:
    """A Windows command-line argument: always quoted, quotes doubled.

    The Run value is a command line, not a path list, so a folder with a space
    (``C:\\Program Files\\SpikeOut``) needs the quotes to stay one argument.
    """
    return '"' + str(path).replace('"', '""') + '"'


def interpreter(executable: str | Path | None = None) -> Path:
    """The Python to start: no console window when ``pythonw.exe`` is there."""
    exe = Path(executable or sys.executable)
    windowless = exe.with_name("pythonw.exe")
    try:
        if windowless.is_file():
            return windowless
    except OSError:  # an inaccessible path is not one we can use
        pass
    return exe


def launch_command(
    executable: str | Path | None = None,
    port: int = DEFAULT_PORT,
    *,
    console: bool = False,
) -> str:
    """The command line Windows runs at login.

    ``-B``: write no ``__pycache__`` into Program Files. ``serve`` is the brain
    only: no task runs until a client asks for one.
    """
    python = Path(executable or sys.executable) if console else interpreter(executable)
    return f"{quote(python)} -B -m spikeout serve --port {int(port)}"


def _winreg():
    import winreg  # noqa: PLC0415 - Windows only, imported where it exists

    return winreg


def read(reg: Any | None = None) -> str | None:
    """The command line Windows would run at login, or None."""
    reg = reg or _winreg()
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_READ) as key:
            value, _kind = reg.QueryValueEx(key, VALUE_NAME)
            return str(value)
    except FileNotFoundError:
        return None
    except OSError as exc:  # a key we may not read is a value we do not have
        if getattr(exc, "winerror", None) == 2:
            return None
        raise


def write(command: str, reg: Any | None = None) -> None:
    reg = reg or _winreg()
    with reg.CreateKeyEx(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_WRITE) as key:
        reg.SetValueEx(key, VALUE_NAME, 0, reg.REG_SZ, command)


def remove(reg: Any | None = None) -> bool:
    """Drop the value. True when there was one, False when there was not."""
    reg = reg or _winreg()
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_SET_VALUE) as key:
            reg.DeleteValue(key, VALUE_NAME)
            return True
    except FileNotFoundError:
        return False
    except OSError as exc:
        # ERROR_FILE_NOT_FOUND (2) when the key or the value is already gone.
        if getattr(exc, "winerror", None) == 2:
            return False
        raise


def describe(command: str | None, expected: str) -> str:
    """One line for `status`: what is set, and whether it is what we would set."""
    if command is None:
        return f"autostart: off (nothing under {RUN_KEY})"
    if command == expected:
        return f"autostart: on ({command})"
    return f"autostart: on, with another command ({command}); `spikeout autostart on` replaces it"


def run(
    action: str,
    out: Callable[[str], None] = print,
    *,
    port: int = DEFAULT_PORT,
    executable: str | Path | None = None,
    reg: Any | None = None,
    platform: str | None = None,
) -> int:
    """`on` / `off` / `status`. Returns the exit status for the CLI."""
    if action not in ACTIONS:
        out(f"unknown action {action!r}: use one of {', '.join(ACTIONS)}")
        return 2
    system = platform or sys.platform
    if system != "win32":
        out(
            "autostart is a Windows setting (the per-user Run key). "
            "On macOS the app is a login item; on Linux your desktop starts it. Nothing changed."
        )
        return 0
    expected = launch_command(executable, port)
    if action == "status":
        out(describe(read(reg), expected))
        return 0
    if action == "on":
        write(expected, reg)
        out(f"autostart: on ({expected})")
        out("Starting at login, in the background: no window opens. `spikeout autostart off` stops it.")
        return 0
    removed = remove(reg)
    out("autostart: off" if removed else "autostart: was already off")
    return 0
