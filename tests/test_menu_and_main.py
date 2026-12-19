import pytest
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


def test_terminal_reset_turns_off_mouse_and_other_modes():
    import io
    import main

    class Tty(io.StringIO):
        def isatty(self): return True
    out = Tty()
    main._reset_terminal(out)
    for code in ("?1000l", "?1003l", "?1006l", "?1004l", "?2004l", "?25h"):
        assert code in out.getvalue()
    quiet = io.StringIO()
    main._reset_terminal(quiet)                 # not a terminal: nothing is written
    assert quiet.getvalue() == ""

    class Broken(Tty):
        def write(self, text): raise BrokenPipeError
    main._reset_terminal(Broken())              # a dead connection is not an error


def test_the_menu_does_not_ask_for_the_mouse_unless_told_to(monkeypatch):
    import main
    seen = []

    class Screen:
        def __init__(self, *args, **kwargs): pass
        def stop_running(self): pass
        def run(self, mouse=True): seen.append(mouse)
    import tui
    monkeypatch.setattr(tui, "TestApp", Screen)
    monkeypatch.setattr(main.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(main.sys.stdout, "isatty", lambda: True)
    main._run_menu(object(), plain=False)
    main._run_menu(object(), plain=False, mouse=True)
    assert seen == [False, True]


def test_the_menu_hands_what_loading_printed_to_the_screen(monkeypatch):
    import main
    got = {}

    class Screen:
        def __init__(self, *args, **kwargs): got.update(kwargs)
        def stop_running(self): pass
        def run(self, mouse=True): pass
    import tui
    monkeypatch.setattr(tui, "TestApp", Screen)
    monkeypatch.setattr(main.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(main.sys.stdout, "isatty", lambda: True)

    def load():
        print("Creating component 'body'")
        return type("P", (), {"shutdown": lambda self: None})()
    monkeypatch.setattr(main, "load_player", load)
    monkeypatch.setattr(main, "_players", [type("P", (), {"shutdown": lambda self: None})()])
    monkeypatch.setattr(main, "_reset_terminal", lambda: None)
    with pytest.raises(SystemExit):
        main.menu(plain=False, mouse=False)
    assert got["startup_output"] == "Creating component 'body'\n"


def test_the_menu_asks_before_stopping_a_copy_that_is_running(monkeypatch):
    import main
    stopped = []
    monkeypatch.setattr(main.service, "running_elsewhere", lambda: [41, 42])
    monkeypatch.setattr(main.service, "stop", lambda: stopped.append(True))
    monkeypatch.setattr(main.typer, "confirm", lambda *a, **k: False)
    with pytest.raises(main.typer.Exit):
        main._stop_the_others_or_quit()
    assert stopped == []                                     # said no: nothing is touched
    monkeypatch.setattr(main.typer, "confirm", lambda *a, **k: True)
    main._stop_the_others_or_quit()
    assert stopped == [True]
    monkeypatch.setattr(main.service, "running_elsewhere", lambda: [])
    monkeypatch.setattr(main.typer, "confirm", lambda *a, **k: pytest.fail("asked with nothing running"))
    main._stop_the_others_or_quit()


def test_closing_the_question_with_ctrl_c_counts_as_no(monkeypatch):
    import main
    monkeypatch.setattr(main.service, "running_elsewhere", lambda: [41])
    monkeypatch.setattr(main.service, "stop", lambda: pytest.fail("stopped without a yes"))

    def abort(*a, **k):
        raise main.typer.Abort()
    monkeypatch.setattr(main.typer, "confirm", abort)
    with pytest.raises(main.typer.Exit):
        main._stop_the_others_or_quit()
