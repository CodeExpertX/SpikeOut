"""The Windows window's decisions, tested without a window.

The window itself is Win32 and Windows-only (`spikeout app`); everything that
can be wrong in a way a user would feel — which arguments a task becomes, what
Background mode demands, what the transcript keeps, how a run ends — is pure
and checked here on any OS.
"""

import pytest

from spikeout import winapp


def test_a_task_becomes_one_run_argument_list():
    assert winapp.task_arguments("open notes", "dry-run") == [
        "run",
        "--text",
        "open notes",
        "--mode",
        "dry-run",
    ]


def test_whitespace_is_collapsed_so_a_pasted_line_stays_one_argument():
    args = winapp.task_arguments("  open   Notes \n and type hi ", "dry-run")
    assert args[2] == "open Notes and type hi"


def test_a_blank_task_never_starts_a_process():
    with pytest.raises(ValueError, match="say what SpikeOut should do"):
        winapp.task_arguments("   \n\t ")


def test_background_needs_an_app_and_says_which():
    with pytest.raises(ValueError, match="needs an app name"):
        winapp.task_arguments("write hello", "background")
    args = winapp.task_arguments("write hello", "background", "notepad")
    assert args[-2:] == ["--private", "notepad"]


def test_an_unknown_mode_is_refused_rather_than_guessed():
    with pytest.raises(ValueError, match="unknown mode"):
        winapp.task_arguments("open notes", "yolo")


def test_one_button_cycles_the_three_modes():
    assert winapp.next_mode("dry-run") == "background"
    assert winapp.next_mode("background") == "drive"
    assert winapp.next_mode("drive") == "dry-run"
    assert winapp.next_mode("nonsense") == "dry-run"


def test_the_child_is_the_cli_the_user_already_has():
    argv = winapp.command_line("open notes", "dry-run", python="C:/SpikeOut/brain/python/pythonw.exe")
    assert argv[:4] == ["C:/SpikeOut/brain/python/pythonw.exe", "-B", "-m", "spikeout"]
    assert argv[4:] == ["run", "--text", "open notes", "--mode", "dry-run"]
    assert argv[0] == "C:/SpikeOut/brain/python/pythonw.exe", "no shell: the path is one argument"


def test_push_to_talk_runs_the_same_task_with_the_voice_flag():
    assert winapp.voice_arguments("dry-run") == ["run", "--voice", "--mode", "dry-run"]
    assert winapp.voice_arguments("drive")[-2:] == ["--mode", "drive"]
    argv = winapp.voice_command_line("dry-run", python="C:/x/python.exe")
    assert argv[:5] == ["C:/x/python.exe", "-B", "-m", "spikeout", "run"]
    assert "--voice" in argv


def test_push_to_talk_obeys_background_and_unknown_modes():
    with pytest.raises(ValueError, match="needs an app name"):
        winapp.voice_arguments("background")
    assert winapp.voice_arguments("background", "notepad")[-2:] == ["--private", "notepad"]
    with pytest.raises(ValueError, match="unknown mode"):
        winapp.voice_arguments("yolo")


def test_the_transcript_keeps_the_newest_lines_only():
    t = winapp.Transcript()
    t.feed("one\r\ntwo\n\nthree\rfour")
    assert t.text() == "one\ntwo\nthree\nfour"
    for i in range(winapp.HISTORY_LINES + 50):
        t.feed(f"line {i}")
    assert len(t.lines) == winapp.HISTORY_LINES
    assert t.lines[-1] == f"line {winapp.HISTORY_LINES + 49}"
    t.clear()
    assert t.text() == ""


def test_how_a_run_ends_is_always_said():
    assert "done" == winapp.summarize(0, False)
    assert "stopped" in winapp.summarize(None, True)
    assert "brain stopped" in winapp.summarize(1, False)
    assert "bad arguments" in winapp.summarize(2, False)
    assert "exit 4" in winapp.summarize(4, False)


def test_the_window_is_only_opened_on_windows(capsys):
    if winapp.sys.platform == "win32":
        pytest.skip("this is the non-Windows message")
    assert winapp.run_window() == 0
    out = capsys.readouterr().out
    assert "needs Windows" in out
