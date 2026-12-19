"""`spikeout autostart`: the Run value, tested without touching a registry.

autostart writes one per-user value (HKCU ...\\Run), so the tests use a fake
registry module with the same small surface: OpenKey, CreateKeyEx, QueryValueEx,
SetValueEx, DeleteValue and the four constants.
"""

from spikeout import autostart


class FakeKey:
    def __init__(self, store, path):
        self.store, self.path = store, path

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeReg:
    HKEY_CURRENT_USER = "HKCU"
    KEY_READ = 1
    KEY_WRITE = 2
    KEY_SET_VALUE = 4
    REG_SZ = 1

    def __init__(self, values=None):
        self.values = dict(values or {})

    def OpenKey(self, root, path, reserved=0, access=0):
        if path not in self.values and access != self.KEY_WRITE:
            raise FileNotFoundError(path)
        return FakeKey(self.values, path)

    def CreateKeyEx(self, root, path, reserved=0, access=0):
        self.values.setdefault(path, {})
        return FakeKey(self.values, path)

    def QueryValueEx(self, key, name):
        if name not in self.values.get(key.path, {}):
            raise FileNotFoundError(name)
        return self.values[key.path][name], self.REG_SZ

    def SetValueEx(self, key, name, reserved, kind, value):
        self.values.setdefault(key.path, {})[name] = value

    def DeleteValue(self, key, name):
        if name not in self.values.get(key.path, {}):
            raise FileNotFoundError(name)
        del self.values[key.path][name]


def test_the_value_is_the_bundled_python_running_the_brain():
    cmd = autostart.launch_command("C:/SpikeOut/brain/python/python.exe", 8765, console=True)
    assert cmd == '"C:/SpikeOut/brain/python/python.exe" -B -m spikeout serve --port 8765'
    assert "pythonw" not in cmd


def test_a_path_with_spaces_stays_one_argument():
    assert autostart.quote(r"C:\Program Files\SpikeOut\python.exe") == r'"C:\Program Files\SpikeOut\python.exe"'
    assert autostart.quote('a"b') == '"a""b"'


def test_on_writes_status_reads_and_off_clears():
    reg = FakeReg()
    said = []
    assert autostart.run("on", said.append, port=8765, executable="C:/x/python.exe", reg=reg, platform="win32") == 0
    assert autostart.read(reg) == autostart.launch_command("C:/x/python.exe", 8765)
    said.clear()
    assert autostart.run("status", said.append, port=8765, executable="C:/x/python.exe", reg=reg, platform="win32") == 0
    assert said[0].startswith("autostart: on")
    said.clear()
    assert autostart.run("off", said.append, reg=reg, platform="win32") == 0
    assert autostart.read(reg) is None
    said.clear()
    assert autostart.run("off", said.append, reg=reg, platform="win32") == 0
    assert said[0] == "autostart: was already off"


def test_a_value_pointing_somewhere_else_is_named_not_hidden():
    reg = FakeReg({autostart.RUN_KEY: {autostart.VALUE_NAME: '"C:/old/python.exe" -m spikeout serve'}})
    said = []
    autostart.run("status", said.append, port=8765, executable="C:/x/python.exe", reg=reg, platform="win32")
    assert "another command" in said[0]
    assert "C:/old/python.exe" in said[0]


def test_other_systems_are_left_alone():
    reg = FakeReg()
    said = []
    assert autostart.run("on", said.append, reg=reg, platform="darwin") == 0
    assert reg.values == {}, "nothing written"
    assert "Windows setting" in said[0]


def test_an_unknown_action_is_a_usage_error():
    said = []
    assert autostart.run("maybe", said.append, platform="win32") == 2
    assert "unknown action" in said[0]
