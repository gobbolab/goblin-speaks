import subprocess
import sys
import types

sys.modules.setdefault("pygame", types.ModuleType("pygame"))

from sequence.menu import SequenceTestMenu


class FakePlayer:
    sequence_names = ["fortune"]
    components = {}

    def play(self, name):
        raise RuntimeError("boom")


def test_menu_survives_a_failing_action(monkeypatch, capsys):
    answers = iter(["1", "0"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    SequenceTestMenu(FakePlayer()).run()
    out = capsys.readouterr().out
    assert "Error: RuntimeError: boom" in out
    assert "Exiting..." in out


def test_menu_exits_when_input_closes(monkeypatch, capsys):
    def closed(prompt=""):
        raise EOFError
    monkeypatch.setattr("builtins.input", closed)
    SequenceTestMenu(FakePlayer()).run()
    assert "Exiting..." in capsys.readouterr().out


def test_update_start_stop_do_not_load_hardware_libraries():
    code = ("import sys; sys.path.insert(0, 'src'); import main; "
            "bad = [m for m in ('board', 'digitalio', 'gpiozero', 'adafruit_blinka', 'audio', 'component_factory') "
            "if m in sys.modules]; print(bad)")
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.stdout.strip() == "[]", result.stderr
