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


def test_busy_pins_give_a_helpful_message(monkeypatch):
    from typer.testing import CliRunner
    import main

    class GpioError(Exception):     # what lgpio raises
        pass

    def busy():
        raise GpioError("'GPIO busy'")

    monkeypatch.setattr(main, "load_player", busy)
    for command in ("menu", "run"):
        result = CliRunner().invoke(main.app, [command])
        assert result.exit_code == 1
        assert "already in use" in result.output
        assert "goblin-speaks stop" in result.output


def test_other_errors_are_not_hidden(monkeypatch):
    from typer.testing import CliRunner
    import main

    def broken():
        raise ValueError("bad config")

    monkeypatch.setattr(main, "load_player", broken)
    result = CliRunner().invoke(main.app, ["menu"])
    assert isinstance(result.exception, ValueError)


def test_busy_detection_follows_the_error_chain():
    import errno
    import main
    wrapped = RuntimeError("could not set up pin")
    wrapped.__cause__ = OSError(errno.EBUSY, "Device or resource busy")
    assert main._is_busy_error(wrapped)
    assert not main._is_busy_error(ValueError("bad config"))


def test_shutting_down_twice_is_harmless():
    from sequence.player import SequencePlayer
    from activator.gpiozero_button import GpioZeroButton

    closed = []

    class Sensor:
        def close(self):
            closed.append(1)

    button = object.__new__(GpioZeroButton)
    button.sensor = Sensor()
    player = object.__new__(SequencePlayer)
    player.activators, player.components = [button], {}
    player.shutdown()
    player.shutdown()
    button.shutdown()
    assert closed == [1]
