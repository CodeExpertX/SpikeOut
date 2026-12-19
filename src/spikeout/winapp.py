"""The Windows desktop window: `spikeout app`.

A small native Win32 window (no extra packages, works with the embeddable
Python the MSI ships) with one text box, a Dry run / Background / Drive
switch, and the run's own output underneath. Enter sends the task, **Talk** (or
Ctrl+Space from anywhere) listens through the microphone and runs what you
said, and **Stop** ends a run.

It is a front end, not a second agent: every task is one
``python -B -m spikeout run --text ...`` child process, so the capture,
accessibility, input and safety paths are exactly the ones the CLI already
uses on Windows. Dry run is the default and clicks nothing.

Everything that can be decided without a window (which arguments a task
turns into, what a mode is called, how output is trimmed) is a pure function
here and tested on any OS. The window itself is Windows-only: elsewhere the
command says where to run it.
"""

from __future__ import annotations

import subprocess
import sys
import threading
from collections import deque
from dataclasses import dataclass, field
from typing import Iterable

MODES = ("dry-run", "background", "drive")
MODE_LABEL = {
    "dry-run": "Dry run: shows what it would do, clicks nothing",
    "background": "Background: acts in one app, the pointer stays put",
    "drive": "Drive: real clicks and keys",
}
HISTORY_LINES = 400  # more than a run prints; older lines scroll away

CLASS_NAME = "SpikeOutWindow"
HOTKEY_ID = 0x5B1
WM_APP = 0x8000


def next_mode(mode: str) -> str:
    """Dry run -> Background -> Drive -> Dry run: one button, no menu."""
    if mode not in MODES:
        return MODES[0]
    return MODES[(MODES.index(mode) + 1) % len(MODES)]


def task_arguments(task: str, mode: str = "dry-run", private: str | None = None) -> list[str]:
    """The `spikeout run` arguments for one task.

    A blank task is refused here: the CLI would exit 2, and an empty line in
    the window is not an error worth a process.
    """
    text = " ".join(task.split())
    if not text:
        raise ValueError("say what SpikeOut should do first")
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}: use one of {', '.join(MODES)}")
    args = ["run", "--text", text, "--mode", mode]
    if mode == "background":
        if not private:
            raise ValueError("Background mode needs an app name (for example notepad)")
        args += ["--private", private]
    return args


def voice_arguments(mode: str = "dry-run", private: str | None = None) -> list[str]:
    """Push to talk: `run --voice` listens until the sentence ends, then runs it."""
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}: use one of {', '.join(MODES)}")
    args = ["run", "--voice", "--mode", mode]
    if mode == "background":
        if not private:
            raise ValueError("Background mode needs an app name (for example notepad)")
        args += ["--private", private]
    return args


def command_line(task: str, mode: str, private: str | None = None, python: str | None = None) -> list[str]:
    """The whole child command, ready for subprocess."""
    return [python or sys.executable, "-B", "-m", "spikeout", *task_arguments(task, mode, private)]


def voice_command_line(mode: str, private: str | None = None, python: str | None = None) -> list[str]:
    """The whole child command for one spoken task."""
    return [python or sys.executable, "-B", "-m", "spikeout", *voice_arguments(mode, private)]


@dataclass
class Transcript:
    """What the window shows: the run's own lines, oldest dropped first."""

    lines: deque[str] = field(default_factory=lambda: deque(maxlen=HISTORY_LINES))

    def feed(self, text: str) -> list[str]:
        """Add a chunk of output (any line breaks), return the lines it held."""
        added: list[str] = []
        for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
            line = raw.rstrip()
            if not line:
                continue
            self.lines.append(line)
            added.append(line)
        return added

    def text(self) -> str:
        return "\n".join(self.lines)

    def clear(self) -> None:
        self.lines.clear()


def summarize(code: int | None, stopped: bool) -> str:
    """One closing line for a run: what the window says when it ends."""
    if stopped:
        return "stopped (Esc twice)"
    if code == 0:
        return "done"
    if code == 1:
        return "the brain stopped the task (the reason is above)"
    if code == 2:
        return "bad arguments: the task was not run"
    return f"the run failed (exit {code})"


# --- the window (Windows only) --------------------------------------------
def _user32():
    import ctypes

    return ctypes.windll.user32, ctypes.windll.kernel32, ctypes.windll.gdi32


def run_window(port: int = 8765) -> int:
    """Open the window and pump its message loop until it closes."""
    if sys.platform != "win32":
        print(
            "spikeout app is the Windows window; it needs Windows. "
            "On macOS use SpikeOut.app, and in any terminal `spikeout run` works here."
        )
        return 0
    import ctypes
    from ctypes import wintypes

    user32, kernel32, gdi32 = _user32()

    # --- signatures we use (so 64-bit handles are not truncated to ints) ---
    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

    user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.DefWindowProcW.restype = LRESULT
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
    user32.GetMessageW.restype = ctypes.c_int
    user32.SendMessageW.restype = LRESULT
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.SetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPCWSTR]
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]

    WS_OVERLAPPEDWINDOW = 0x00CF0000
    WS_CHILD, WS_VISIBLE = 0x40000000, 0x10000000
    WS_BORDER, WS_VSCROLL = 0x00800000, 0x00200000
    ES_MULTILINE, ES_AUTOVSCROLL, ES_READONLY = 0x0004, 0x0040, 0x0800
    ES_AUTOHSCROLL = 0x0080
    BS_PUSHBUTTON = 0x00000000
    WM_CREATE, WM_DESTROY, WM_COMMAND, WM_CLOSE = 0x0001, 0x0002, 0x0111, 0x0010
    WM_TIMER, WM_HOTKEY = 0x0113, 0x0312
    SW_SHOWNORMAL, SW_RESTORE = 1, 9
    MOD_CONTROL, MOD_NOREPEAT = 0x0002, 0x4000
    VK_SPACE = 0x20
    CREATE_NO_WINDOW = 0x08000000
    DEFAULT_GUI_FONT = 17
    SetTimer, KillTimer = user32.SetTimer, user32.KillTimer

    id_out, id_in, id_run, id_mode, id_stop, id_talk = 1001, 1002, 1003, 1004, 1005, 1006
    state = {
        "mode": "dry-run",
        "private": None,
        "proc": None,
        "queue": deque(),
        "lock": threading.Lock(),
        "transcript": Transcript(),
    }

    def post(line: str) -> None:
        with state["lock"]:
            state["queue"].append(line)

    def pump_output(proc: subprocess.Popen) -> None:
        """Reader thread: every line the child prints goes to the window."""
        assert proc.stdout is not None
        for line in proc.stdout:
            post(line.rstrip("\r\n"))
        code = proc.wait()
        post(f"__END__{code}")

    def running() -> bool:
        return state["proc"] is not None and state["proc"].poll() is None

    def launch(hwnd, argv: list[str], label: str) -> None:
        if running():
            post("a task is still running: press Stop first")
            return
        state["transcript"].clear()
        post(label)
        try:
            proc = subprocess.Popen(
                argv,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=CREATE_NO_WINDOW,
            )
        except OSError as exc:
            post(f"cannot start the client: {exc}")
            return
        state["proc"] = proc
        threading.Thread(target=pump_output, args=(proc,), daemon=True).start()

    def start(hwnd, task: str) -> None:
        try:
            argv = command_line(task, state["mode"], state["private"])
        except ValueError as exc:
            post(str(exc))
            return
        launch(hwnd, argv, f"> {task}   [{state['mode']}]")

    def talk(hwnd) -> None:
        """Push to talk: the same run, with the task spoken instead of typed."""
        try:
            argv = voice_command_line(state["mode"], state["private"])
        except ValueError as exc:
            post(str(exc))
            return
        launch(hwnd, argv, f"> listening…   [{state['mode']}]   say what you want, it stops on silence")

    def stop() -> None:
        proc = state["proc"]
        if proc is not None and proc.poll() is None:
            proc.terminate()
            post("__END__stop")

    def text_of(hwnd) -> str:
        n = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        return buf.value

    def redraw(hwnd) -> None:
        user32.SetWindowTextW(hwnds["out"], state["transcript"].text())
        user32.SetWindowTextW(hwnds["mode"], MODE_LABEL[state["mode"]])

    hwnds: dict[str, int] = {}

    def on_command(hwnd, wparam: int) -> None:
        control, code = (wparam & 0xFFFF), (wparam >> 16) & 0xFFFF
        if code != 0:  # BN_CLICKED
            return
        if control == id_run:
            task = text_of(hwnds["in"])
            start(hwnd, task)
        elif control == id_talk:
            talk(hwnd)
        elif control == id_mode:
            state["mode"] = next_mode(state["mode"])
            if state["mode"] == "background":
                post('Background mode: the app is the one in SpikeOut\'s config (`private = "notepad"`)')
                state["private"] = None
            redraw(hwnd)
        elif control == id_stop:
            stop()

    def on_timer(hwnd) -> None:
        with state["lock"]:
            pending = list(state["queue"])
            state["queue"].clear()
        if not pending:
            return
        for line in pending:
            if line.startswith("__END__"):
                code = line[len("__END__") :]
                stopped = code == "stop"
                state["transcript"].feed(summarize(None if stopped else int(code), stopped))
                state["proc"] = None
            else:
                state["transcript"].feed(line)
        redraw(hwnd)

    def wndproc(hwnd, msg, wparam, lparam):
        if msg == WM_CREATE:
            base = 24
            user32.CreateWindowExW(
                0, "STATIC", "SpikeOut", WS_CHILD | WS_VISIBLE, base, base, 720, 24, hwnd, None, None, None
            )
            hwnds["in"] = user32.CreateWindowExW(
                0x00000200,  # WS_EX_CLIENTEDGE
                "EDIT",
                "",
                WS_CHILD | WS_VISIBLE | WS_BORDER | ES_AUTOHSCROLL,
                base,
                base + 34,
                720,
                28,
                hwnd,
                id_in,
                None,
                None,
            )
            hwnds["run"] = user32.CreateWindowExW(
                0,
                "BUTTON",
                "Run",
                WS_CHILD | WS_VISIBLE | BS_PUSHBUTTON,
                base,
                base + 74,
                90,
                30,
                hwnd,
                id_run,
                None,
                None,
            )
            hwnds["mode"] = user32.CreateWindowExW(
                0,
                "BUTTON",
                MODE_LABEL[state["mode"]],
                WS_CHILD | WS_VISIBLE | BS_PUSHBUTTON,
                base + 100,
                base + 74,
                520,
                30,
                hwnd,
                id_mode,
                None,
                None,
            )
            hwnds["stop"] = user32.CreateWindowExW(
                0,
                "BUTTON",
                "Stop",
                WS_CHILD | WS_VISIBLE | BS_PUSHBUTTON,
                base + 630,
                base + 74,
                90,
                30,
                hwnd,
                id_stop,
                None,
                None,
            )
            hwnds["out"] = user32.CreateWindowExW(
                0x00000200,
                "EDIT",
                "",
                WS_CHILD | WS_VISIBLE | WS_BORDER | WS_VSCROLL | ES_MULTILINE | ES_AUTOVSCROLL | ES_READONLY,
                base,
                base + 118,
                720,
                360,
                hwnd,
                id_out,
                None,
                None,
            )
            for key in ("in", "out", "mode", "stop", "talk"):
                user32.SendMessageW(hwnds[key], 0x0030, ctypes.c_void_p(gdi32.GetStockObject(DEFAULT_GUI_FONT)), 0)
            user32.SendMessageW(hwnds["out"], 0x00C5, 0, 0)  # EM_SETLIMITTEXT
            hwnds["hwnd"] = hwnd
            user32.RegisterHotKey(None, HOTKEY_ID, MOD_CONTROL | MOD_NOREPEAT, VK_SPACE)
            SetTimer(hwnd, 1, 100, None)
            user32.SetFocus(hwnds["in"])
            return 0
        if msg == WM_COMMAND:
            on_command(hwnd, wparam)
            return 0
        if msg == WM_TIMER:
            on_timer(hwnd)
            return 0
        if msg == WM_HOTKEY:
            user32.ShowWindow(hwnd, SW_RESTORE)
            user32.SetForegroundWindow(hwnd)
            talk(hwnd)
            return 0
        if msg == WM_CLOSE:
            stop()
            user32.DestroyWindow(hwnd)
            return 0
        if msg == WM_DESTROY:
            user32.UnregisterHotKey(None, HOTKEY_ID)
            KillTimer(hwnd, 1)
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    proc = WNDPROC(wndproc)
    hinst = kernel32.GetModuleHandleW(None)

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [
            ("style", wintypes.UINT),
            ("lpfnWndProc", WNDPROC),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE),
            ("hIcon", wintypes.HICON),
            ("hCursor", wintypes.HANDLE),
            ("hbrBackground", wintypes.HBRUSH),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
        ]

    wc = WNDCLASSW()
    wc.style = 0x0002 | 0x0001  # CS_HREDRAW | CS_VREDRAW
    wc.lpfnWndProc = proc
    wc.hInstance = hinst
    wc.hCursor = user32.LoadCursorW(None, 32512)  # IDC_ARROW
    wc.hbrBackground = gdi32.GetStockObject(0)  # WHITE_BRUSH
    wc.lpszClassName = CLASS_NAME
    if not user32.RegisterClassW(ctypes.byref(wc)):
        print("cannot register the SpikeOut window class", file=sys.stderr)
        return 1

    hwnd = user32.CreateWindowExW(
        0,
        CLASS_NAME,
        "SpikeOut",
        WS_OVERLAPPEDWINDOW,
        120,
        120,
        790,
        580,
        None,
        None,
        hinst,
        None,
    )
    if not hwnd:
        print("cannot create the SpikeOut window", file=sys.stderr)
        return 1
    user32.ShowWindow(hwnd, SW_SHOWNORMAL)
    msg = wintypes.MSG()
    while True:
        got = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
        if got == 0:
            break
        if got == -1:
            return 1
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))
    return 0


def main(argv: Iterable[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    port = 8765
    for i, a in enumerate(args):
        if a == "--port" and i + 1 < len(args):
            port = int(args[i + 1])
    return run_window(port)


if __name__ == "__main__":
    raise SystemExit(main())
