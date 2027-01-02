"""What the brain says when the microphone cannot be opened.

The mic itself needs hardware (sounddevice and PortAudio), so the parts that
decide what a user reads are pure: a desktop with no input device, a device
another program holds, and the OS privacy switch each get their own sentence.
"""

from spikeout.audio import sources


class PortAudioError(Exception):
    pass


def test_no_input_device_on_windows_names_sound_and_privacy():
    said = sources.mic_unavailable(PortAudioError("Error opening InputStream: No default input device."), "win32")
    assert said.startswith("no microphone")
    assert "Settings > System > Sound" in said
    assert "Privacy & security > Microphone" in said


def test_no_input_device_elsewhere_is_said_without_windows_pages():
    said = sources.mic_unavailable(PortAudioError("no default input device"), "darwin")
    assert "no default input device" in said
    assert "Settings > System > Sound" not in said


def test_a_device_another_program_holds_says_so():
    said = sources.mic_unavailable(PortAudioError("Device unavailable"), "win32")
    assert "held by another program" in said


def test_a_denied_permission_points_at_the_microphone_switch():
    said = sources.mic_unavailable(OSError("Access is denied"), "win32")
    assert "not allowed" in said
    assert "Privacy & security > Microphone" in said
    said = sources.mic_unavailable(OSError("EACCES"), "darwin")
    assert "System Settings > Privacy & Security > Microphone" in said
    # Linux has no per-app prompt: the desktop's switch and the audio server.
    said = sources.mic_unavailable(OSError("EACCES"), "linux")
    assert "PipeWire or PulseAudio" in said
    assert "System Settings" not in said
    assert "Settings > Privacy & security > Microphone" not in said


def test_an_unknown_driver_error_keeps_the_drivers_own_words():
    said = sources.mic_unavailable(PortAudioError("WASAPI error 0x88890008"), "win32")
    assert said.startswith("cannot open the microphone")
    assert "WASAPI" in said


def test_an_empty_error_still_names_something():
    said = sources.mic_unavailable(PortAudioError(""), "linux")
    assert said == "cannot open the microphone: PortAudioError"
