import pytest
import subprocess
import threading
import sys
import types

sys.modules.setdefault("pygame", types.ModuleType("pygame"))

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
    monkeypatch.setattr(main, "_interactive", lambda: True)
    monkeypatch.setattr(main.service, "running_elsewhere", lambda: [])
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
    monkeypatch.setattr(main, "_interactive", lambda: True)
    monkeypatch.setattr(main.service, "running_elsewhere", lambda: [])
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
    player.activators, player.components, player.audio = [button], {}, None
    player._halt, player._interrupt, player._running = threading.Event(), threading.Event(), None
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
    main._run_menu(Screen, object())
    main._run_menu(Screen, object(), mouse=True)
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
    monkeypatch.setattr(main, "_interactive", lambda: True)
    monkeypatch.setattr(main.service, "running_elsewhere", lambda: [])

    def load():
        print("Creating component 'body'")
        return type("P", (), {"shutdown": lambda self: None})()
    monkeypatch.setattr(main, "load_player", load)
    monkeypatch.setattr(main, "_players", [type("P", (), {"shutdown": lambda self: None})()])
    monkeypatch.setattr(main, "_reset_terminal", lambda: None)
    with pytest.raises(SystemExit):
        main.menu(mouse=False)
    assert got["startup_output"] == "Creating component 'body'\n"


def test_the_menu_will_not_start_without_a_terminal(monkeypatch):
    from typer.testing import CliRunner
    import main
    monkeypatch.setattr(main, "load_player", lambda: pytest.fail("loaded the components"))
    result = CliRunner().invoke(main.app, ["menu"])         # a test run has no terminal
    assert result.exit_code == 1
    assert "needs an interactive terminal" in result.output


def test_the_menu_will_not_stop_the_service_from_inside_its_own_session(monkeypatch):
    import main
    monkeypatch.setattr(main.service, "running_elsewhere", lambda: [41])
    monkeypatch.setattr(main.service, "inside_session", lambda: True)
    monkeypatch.setattr(main.service, "stop", lambda: pytest.fail("stopped the session it runs in"))
    monkeypatch.setattr(main.typer, "confirm", lambda *a, **k: pytest.fail("asked"))
    with pytest.raises(main.typer.Exit):
        main._stop_the_others_or_quit()


def test_the_menu_asks_before_stopping_a_copy_that_is_running(monkeypatch):
    import main
    monkeypatch.setattr(main.service, "inside_session", lambda: False)
    stopped = []
    monkeypatch.setattr(main.service, "running_elsewhere", lambda: [41, 42])
    monkeypatch.setattr(main.service, "stop", lambda: stopped.append(True))
    monkeypatch.setattr(main.typer, "confirm", lambda *a, **k: False)
    with pytest.raises(main.typer.Exit):
        main._stop_the_others_or_quit()
    assert stopped == []                                     # said no: nothing is touched
    monkeypatch.setattr(main.typer, "confirm", lambda *a, **k: True)
    monkeypatch.setattr(main.service, "service_running", lambda: False)
    assert main._stop_the_others_or_quit() is False          # a stray menu, not the service, was stopped
    assert stopped == [True]
    monkeypatch.setattr(main.service, "service_running", lambda: True)
    assert main._stop_the_others_or_quit() is True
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


def _menu_setup(monkeypatch, load):
    import main
    calls = []
    monkeypatch.setattr(main, "_interactive", lambda: True)
    monkeypatch.setattr(main.service, "running_elsewhere", lambda: [7])
    monkeypatch.setattr(main.service, "service_running", lambda: True)
    monkeypatch.setattr(main.service, "stop", lambda: calls.append("stop"))
    monkeypatch.setattr(main.service, "start", lambda: calls.append("start"))
    monkeypatch.setattr(main.typer, "confirm", lambda text, **k: calls.append(text) or True)
    monkeypatch.setattr(main, "load_player", load)
    monkeypatch.setattr(main, "_reset_terminal", lambda: None)
    player = type("P", (), {"shutdown": lambda self: None})()
    monkeypatch.setattr(main, "_players", [player])
    import tui

    class Screen:
        def __init__(self, *a, **k): pass
        def stop_running(self): pass
        def run(self, mouse=True): pass
    monkeypatch.setattr(tui, "TestApp", Screen)
    return calls, player


def test_after_the_menu_it_offers_to_start_the_service_it_stopped(monkeypatch):
    import main
    calls, player = _menu_setup(monkeypatch, lambda: player_holder[0])
    player_holder = [player]
    with pytest.raises(SystemExit):
        main.menu(mouse=False)
    assert "Stop it and continue" in calls[0] and calls[1] == "stop"
    assert "Start it again" in calls[2] and calls[3] == "start"


def test_a_menu_that_could_not_load_still_offers_to_start_the_service(monkeypatch):
    import main

    def broken():
        raise ValueError("bad config")
    calls, _ = _menu_setup(monkeypatch, broken)
    with pytest.raises(ValueError):
        main.menu(mouse=False)
    assert calls[-2:] == ["The background service was stopped for the menu. Start it again?", "start"]


def _set_config(values):
    import config
    config.Config._instance = object.__new__(config.Config)
    config.Config._instance._config = values


def test_the_button_checks_its_settings_and_passes_the_bounce_time(monkeypatch):
    from activator import gpiozero_button as module
    made = []
    monkeypatch.setattr(module, "Button", lambda pin, **kw: made.append((pin, kw)) or object())
    _set_config({"activators": {"a": {"trigger_pin": 17, "bounce_time": 0}, "b": {}, "c": {"trigger_pin": 99},
                                "d": {"trigger_pin": "x"}}})
    module.GpioZeroButton("activators.a")
    module.GpioZeroButton("activators.b")
    assert made == [(17, {"pull_up": True, "bounce_time": None}), (21, {"pull_up": True, "bounce_time": 0.05})]
    for name in ("c", "d"):
        with pytest.raises(ValueError, match=f"activators.{name}.trigger_pin"):
            module.GpioZeroButton(f"activators.{name}")


def test_a_config_file_with_a_yaml_error_stops_the_load_with_a_clear_message(tmp_path, monkeypatch, capsys):
    import config
    import main
    bad = tmp_path / "config.yml"
    bad.write_text("components: [unclosed\n")
    monkeypatch.setattr(config, "CONFIG_PATH", bad)
    config.Config._instance = None
    try:
        with pytest.raises(config.ConfigError, match="Could not read"):
            config.Config()
        config.Config._instance = None
        monkeypatch.setattr(main, "load_player", lambda: config.Config())
        with pytest.raises(main.typer.Exit):
            main._load_player_or_explain()
        assert "Could not read" in capsys.readouterr().out
    finally:
        config.Config._instance = None


def test_a_reload_makes_plugins_be_read_again(monkeypatch):
    import main
    from plugin import PluginLoader
    PluginLoader._plugins["x"] = {"cached": object}
    monkeypatch.setattr(main, "load_player", lambda: "new")

    class Old:
        def shutdown(self): pass
    assert main.reload_player(Old()) == "new"
    assert PluginLoader._plugins == {}


def test_run_exit_codes_tell_the_launcher_what_to_do(monkeypatch):
    import main
    from typer.testing import CliRunner
    monkeypatch.setattr(main, "_exit_on_signals", lambda: None)
    for error, code in ((ValueError("No 'components' section"), 1), (RuntimeError("i2c went away"), 70),
                        (OSError("no such device"), 70)):
        def broken(error=error):
            raise error
        monkeypatch.setattr(main, "load_player", broken)
        result = CliRunner().invoke(main.app, ["run"])
        assert result.exit_code == code, (error, result.output)


def test_waiting_survives_signals_that_are_handled_and_return():
    import signal
    import main
    hits = []
    old = signal.signal(signal.SIGALRM, lambda *a: hits.append(1))      # a library's handler that just returns
    try:
        signal.setitimer(signal.ITIMER_REAL, 0.05, 0.05)
        threading.Timer(0.4, lambda: signal.raise_signal(signal.SIGINT)).start()
        with pytest.raises(KeyboardInterrupt):
            main._wait_forever()                # only the SIGINT ends it, not the earlier alarms
        assert len(hits) >= 2
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


def test_the_logs_command_shows_the_latest_lines_and_the_path(tmp_path, monkeypatch):
    import typer.testing
    import main
    log = tmp_path / "goblin.log"
    monkeypatch.setenv("GOBLIN_LOG_FILE", str(log))
    run = typer.testing.CliRunner().invoke
    missing = run(main.app, ["logs"])
    assert missing.exit_code == 1 and "no log file" in missing.output
    (tmp_path / "goblin.log.1").write_text("old 1\nold 2\n")
    log.write_text("".join(f"line {i}\n" for i in range(1, 6)))
    assert run(main.app, ["logs", "-n", "2"]).output == "line 4\nline 5\n"
    assert run(main.app, ["logs", "-n", "7"]).output.splitlines() == ["old 1", "old 2"] + [f"line {i}" for i in range(1, 6)]
    assert run(main.app, ["logs", "-n", "0"]).output.splitlines() == ["old 1", "old 2"] + [f"line {i}" for i in range(1, 6)]
    assert run(main.app, ["logs", "--path"]).output.strip() == str(log)


def test_following_the_log_shows_new_lines_and_survives_rotation(tmp_path):
    import threading
    import logs
    log = tmp_path / "goblin.log"
    log.write_text("before\n")
    seen, done = [], threading.Event()
    thread = threading.Thread(target=logs.follow, args=(log, seen.append, done.is_set, 0.02))
    thread.start()
    try:
        import time
        time.sleep(0.2)
        with open(log, "a") as handle:
            handle.write("one\n")
        time.sleep(0.2)
        log.rename(tmp_path / "goblin.log.1")
        log.write_text("two\n")                 # a rotated, new file is read from its start
        time.sleep(0.3)
    finally:
        done.set()
        thread.join(5)
    assert seen == ["one", "two"]


def test_run_prints_line_by_line_even_into_a_pipe():
    """A packaged app ignores PYTHONUNBUFFERED: without this, lines sit in a buffer while a slow start-up runs."""
    import os
    import time
    from pathlib import Path
    src = Path(__file__).resolve().parent.parent / "src"
    code = "import time, main; main._show_output_as_it_happens(); print('first line'); time.sleep(20)"
    env = {k: v for k, v in os.environ.items() if k != "PYTHONUNBUFFERED"}
    env["PYTHONPATH"] = str(src)
    process = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True, env=env)
    try:
        began = time.monotonic()
        assert process.stdout.readline().strip().endswith("first line")      # the logo etc. may come first
        assert time.monotonic() - began < 15                                  # while the process is still busy
    finally:
        process.kill()
        process.wait()


# ----- starting with a config that is wrong -----

def _run_with(monkeypatch, tmp_path, text, web=True):
    """`goblin-speaks run` on this config, up to where it would wait. Returns (result, what the page was given)."""
    from typer.testing import CliRunner
    import config
    import main
    path = tmp_path / "config.yml"
    path.write_text(text)
    monkeypatch.setattr(config, "CONFIG_PATH", path)
    config.Config._instance = None
    seen = {}

    def start_web():
        seen["player"] = main._current_player()
        seen["settings"] = config.Config().get("web", {})
        return type("Web", (), {"stop": lambda self: None})() if web else None
    monkeypatch.setattr(main, "_start_web", start_web)
    monkeypatch.setattr(main, "_wait_forever", lambda: None)
    monkeypatch.setattr(main, "_exit_on_signals", lambda: None)
    try:
        return CliRunner().invoke(main.app, ["run"]), seen
    finally:
        config.Config._instance = None


OLD_BLOCK = """config_version: 3
sequences:
  fortune:
    sounds: [fortune]
    blocks:
      - {component: body, action: animate, during: [fortune]}
"""


@pytest.mark.parametrize("text", [OLD_BLOCK, "components: [unclosed\n", "config_version: 99\n", "- a list\n"])
def test_a_wrong_config_still_starts_the_web_page_with_nothing_loaded(monkeypatch, tmp_path, text):
    result, seen = _run_with(monkeypatch, tmp_path, text)
    assert result.exit_code == 0, result.output
    player = seen["player"]
    assert player.problem and player.components == {} and player.sequence_names == []
    assert "Nothing is loaded" in result.output
    with pytest.raises(ValueError, match="until the config is fixed"):
        player._check({})


def test_without_a_web_page_a_wrong_config_stops(monkeypatch, tmp_path):
    result, _ = _run_with(monkeypatch, tmp_path, OLD_BLOCK, web=False)
    assert result.exit_code == 1


def test_the_password_is_kept_when_the_rest_cannot_be_read(monkeypatch, tmp_path):
    text = "web:\n  auth: password\n  password_hash: abc\ncomponents: [unclosed\n"
    result, seen = _run_with(monkeypatch, tmp_path, text)
    assert result.exit_code == 0 and seen["settings"] == {"auth": "password", "password_hash": "abc"}


@pytest.mark.parametrize("text", [
    "web:\n  auth: password\n   password_hash: abc\n",           # the web settings are the broken part
    "{web: {auth: password}, x: [}\n",                            # all on one line
    "auth: password\nx: [unclosed\n",                             # the settings have lost their indent
    "web: {auth: pasword, password_hash: abc}\n" + OLD_BLOCK,     # a typo must not turn the password off
    "web: auth=password\n",
])
def test_the_page_never_comes_up_less_protected_than_asked(monkeypatch, tmp_path, text):
    result, seen = _run_with(monkeypatch, tmp_path, text)
    assert result.exit_code == 1 and seen == {}, result.output
