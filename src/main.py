import contextlib
import errno
import io
import os
import signal
import threading
import typer
import sys
import service
from version import __version__
from update import perform_update
from terminal_helper import print_logo

# The hardware libraries are imported inside the commands that need them, so that
# update, start and stop still work when a build cannot load them.

app = typer.Typer(help="Goblin Speaks fortune teller software")

EXIT_TIMEOUT_S = 5
_stop_hooks = []    # called on a signal, to end whatever is still running in another thread


def _exit_on_signals():
    """Turn SIGTERM and SIGHUP (tmux kill-session, a closed SSH window) into a normal exit, so motors are released."""
    def _raise(signum, frame):
        for ignored in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(ignored, signal.SIG_IGN)     # a second signal must not interrupt the shutdown
        watchdog = threading.Timer(EXIT_TIMEOUT_S, _force_exit)
        watchdog.daemon = True
        watchdog.start()
        for hook in _stop_hooks:
            hook()
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, _raise)
    signal.signal(signal.SIGHUP, _raise)


def _force_exit():
    """The normal exit is stuck (a busy thread, a dead terminal): release the hardware and end the process."""
    release = threading.Thread(target=lambda: _players and _current_player().shutdown(), daemon=True)
    release.start()
    release.join(3)
    os._exit(0)


def _is_busy_error(error):
    """True for the "pin already claimed" errors the GPIO libraries raise (lgpio, gpiod, gpiozero)."""
    while error is not None:
        text = f"{type(error).__name__} {error}".lower()
        if (isinstance(error, OSError) and error.errno == errno.EBUSY) \
                or "busy" in text or "inuse" in text or "in use" in text:
            return True
        error = error.__cause__ or error.__context__
    return False


def _load_player_or_explain():
    try:
        return load_player()
    except Exception as error:
        if not _is_busy_error(error):
            raise
        typer.secho("The GPIO pins are already in use.", fg=typer.colors.RED, bold=True)
        typer.echo("Another copy of Goblin Speaks is probably running, such as the background service.\n"
                   "Stop it, then try again:\n\n"
                   "    goblin-speaks stop\n\n"
                   "(Start it again afterwards with 'goblin-speaks start'.)")
        typer.echo(f"\nDetails: {type(error).__name__}: {error}")
        raise typer.Exit(code=1)


@app.command()
def run():
    _exit_on_signals()
    print_logo(__version__)
    player = _load_player_or_explain()
    if not player.activators:
        print("No activators configured. Shutting down...")
        player.shutdown()
        sys.exit(1)
    print("Ready. Waiting for activation...")
    try:
        signal.pause()
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        player.shutdown()

@app.command()
def menu(plain: bool = typer.Option(False, "--plain", help="Use the numbered text menu instead of the full-screen one."),
         mouse: bool = typer.Option(False, "--mouse", help="Let the full-screen menu use the mouse. If the connection "
                                    "drops, the terminal may then fill with mouse codes until you type 'reset'.")):
    """Test components and play sequences."""
    _exit_on_signals()
    _stop_the_others_or_quit()
    fullscreen = _fullscreen_wanted(plain)
    if fullscreen:
        # what the components print while loading goes to the opening screen and the log, not under the screen
        loading = io.StringIO()
        try:
            with contextlib.redirect_stdout(loading), contextlib.redirect_stderr(loading):
                player = _load_player_or_explain()
        except BaseException:
            sys.stdout.write(loading.getvalue())
            raise
        startup_output = loading.getvalue()
    else:
        print_logo(__version__)         # the full-screen menu shows it on its own opening screen
        player = _load_player_or_explain()
        startup_output = None
    try:
        _run_menu(player, plain, mouse, startup_output)
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        _current_player().shutdown()    # not `player`: the screen may have reloaded the components
        _reset_terminal()
    sys.exit(0)


# Turn off everything the full-screen menu may have switched on in the terminal: mouse reporting,
# focus reports, bracketed paste, the enhanced keyboard mode; and show the cursor again.
TERMINAL_RESET = "\x1b[?1000l\x1b[?1003l\x1b[?1015l\x1b[?1006l\x1b[?1016l\x1b[?1004l\x1b[?2004l\x1b[<u\x1b[?25h"


def _reset_terminal(stream=None):
    """Best effort, after the menu ends. When the connection is already gone nothing can reach the terminal."""
    stream = stream or sys.__stdout__
    try:
        if stream.isatty():
            stream.write(TERMINAL_RESET)
            stream.flush()
    except (OSError, ValueError, AttributeError):
        pass


def _stop_the_others_or_quit():
    """Only one copy can hold the GPIO pins. If another is running (usually the background service), ask first."""
    others = service.running_elsewhere()
    if not others:
        return
    typer.secho(f"Goblin Speaks is already running (process {', '.join(map(str, others))}); "
                "the menu cannot start while it holds the motors and sensors.", fg=typer.colors.YELLOW, bold=True)
    try:
        agreed = typer.confirm("Stop it and continue with the menu?", default=False)
    except typer.Abort:
        agreed = False
    if not agreed:
        typer.echo("Left it running. Nothing was started.")
        raise typer.Exit(code=1)
    service.stop()
    typer.echo("Starting the menu. 'goblin-speaks start' brings the background service back afterwards.")


def _fullscreen_wanted(plain):
    """The full-screen menu needs a real terminal; pipes get the numbered one."""
    return not plain and sys.stdin.isatty() and sys.stdout.isatty()


def _run_menu(player, plain, mouse=False, startup_output=None):
    if _fullscreen_wanted(plain):
        # Without the mouse and the enhanced keyboard mode, a dropped connection leaves much less to go
        # wrong in the terminal: it can only be put right by the program, which is no longer there.
        os.environ.setdefault("TEXTUAL_DISABLE_KITTY_KEY", "1")
        try:
            from tui import TestApp
        except ImportError as error:
            print(startup_output or "", end="")
            print(f"Full-screen menu unavailable ({error}); using the numbered menu.")
        else:
            screen = TestApp(player, __version__, reloader=reload_player, startup_output=startup_output)
            _stop_hooks.append(screen.stop_running)
            screen.run(mouse=mouse)
            return
    from sequence import SequenceTestMenu
    SequenceTestMenu(player).run()

@app.command()
def start():
    """
    Starts the machine in its background tmux session.
    """
    service.start()

@app.command()
def stop():
    """
    Stops the machine, including any menu or run left behind by a dropped SSH session.
    """
    service.stop()

@app.command()
def update():
    """
    Pulls the latest release of Goblin Speaks and runs the installer.
    """
    perform_update()

@app.command()
def plugin(component_type: str, name: str):
    """Create a new plugin skeleton file. Usage: goblin-speaks plugin dispenser my_dispenser"""
    from plugin import create_plugin
    try:
        create_plugin(component_type, name)
    except (ValueError, FileExistsError) as e:
        print(e)
        sys.exit(1)

_players = []     # the most recently built player is the one to shut down


def _current_player():
    return _players[-1]


def reload_player(old):
    """Shut the old player down, forget the loaded config, and build a new player from the file."""
    old.shutdown()
    for name in ('config', 'src.config'):       # the code imports the module under both names
        module = sys.modules.get(name)
        if module is not None:
            module.Config._instance = None
    return load_player()


def load_player():
    from audio import AudioPlayer
    from sequence import SequencePlayer
    from component_factory import ComponentFactory
    from activator import ActivatorFactory
    activators = ActivatorFactory.create_all()
    components = ComponentFactory.create_all()
    components['audio'] = AudioPlayer()
    player = SequencePlayer(components, activators)
    _players.append(player)
    return player

if __name__ == "__main__":
    app()