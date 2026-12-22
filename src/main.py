import contextlib
import errno
import io
import os
import signal
import threading
import typer
import sys
from pathlib import Path
import service
from config import CONFIG_VERSION, ConfigError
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
        if isinstance(error, ConfigError):
            typer.secho(str(error), fg=typer.colors.RED)
            raise typer.Exit(code=1)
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

def _interactive():
    return sys.stdin.isatty() and sys.stdout.isatty()


@app.command()
def menu(mouse: bool = typer.Option(False, "--mouse", help="Let the menu use the mouse. If the connection "
                                    "drops, the terminal may then fill with mouse codes until you type 'reset'.")):
    """Test components and play sequences, in a full-screen menu."""
    _exit_on_signals()
    if not _interactive():
        typer.secho("The menu needs an interactive terminal. Run it from a shell (over SSH is fine), "
                    "not from a pipe or a script.", fg=typer.colors.RED)
        raise typer.Exit(code=1)
    try:
        from tui import TestApp
    except ImportError as error:
        typer.secho(f"The menu cannot start: {error}", fg=typer.colors.RED)
        raise typer.Exit(code=1)
    stopped_service = _stop_the_others_or_quit()
    try:
        # what the components print while loading goes to the log on the opening screen, not under it
        loading = io.StringIO()
        try:
            with contextlib.redirect_stdout(loading), contextlib.redirect_stderr(loading):
                player = _load_player_or_explain()
        except BaseException:
            sys.stdout.write(loading.getvalue())
            raise
        try:
            _run_menu(TestApp, player, mouse, loading.getvalue())
        except (KeyboardInterrupt, SystemExit):
            pass
        finally:
            _current_player().shutdown()    # not `player`: the screen may have reloaded the components
            _reset_terminal()
    finally:
        if stopped_service:         # also after a menu that could not start: do not leave the machine off
            _offer_to_start_the_service()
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
    """Only one copy can hold the GPIO pins. If another is running (usually the background service), ask first.
    Returns True when the background service was among what it stopped, so the menu can offer to start it again."""
    others = service.running_elsewhere()
    if not others:
        return False
    if service.inside_session():
        typer.secho("This terminal is the background service's own tmux session, so stopping the service "
                    "would close it. Leave it (Ctrl+B then D), and run the menu from a normal shell.",
                    fg=typer.colors.RED)
        raise typer.Exit(code=1)
    typer.secho(f"Goblin Speaks is already running (process {', '.join(map(str, others))}); "
                "the menu cannot start while it holds the motors and sensors.", fg=typer.colors.YELLOW, bold=True)
    try:
        agreed = typer.confirm("Stop it and continue with the menu?", default=False)
    except typer.Abort:
        agreed = False
    if not agreed:
        typer.echo("Left it running. Nothing was started.")
        raise typer.Exit(code=1)
    was_service = service.service_running()
    service.stop()
    typer.echo("Starting the menu.")
    return was_service


def _offer_to_start_the_service():
    """The menu stopped the background service to take its place; the machine should not stay off by accident."""
    try:
        if typer.confirm("The background service was stopped for the menu. Start it again?", default=True):
            service.start()
        else:
            typer.echo("Left stopped. Start it later with 'goblin-speaks start'.")
    except (typer.Abort, typer.Exit):
        pass


def _run_menu(menu_app, player, mouse=False, startup_output=None):
    # Without the mouse and the enhanced keyboard mode, a dropped connection leaves much less to go
    # wrong in the terminal: it can only be put right by the program, which is no longer there.
    os.environ.setdefault("TEXTUAL_DISABLE_KITTY_KEY", "1")
    screen = menu_app(player, __version__, reloader=reload_player, startup_output=startup_output)
    _stop_hooks.append(screen.stop_running)
    screen.run(mouse=mouse)


def _config_path(path):
    import config
    return Path(path) if path else config.CONFIG_PATH


@app.command()
def check(config: Path = typer.Option(None, "--config", help="Check this file instead of the machine's config."),
          strict: bool = typer.Option(False, "--strict", help="Treat warnings as errors.")):
    """Check the config file for mistakes, without touching any hardware."""
    import config_check
    path = _config_path(config)
    findings = config_check.check_file(path)
    errors, warnings = config_check.errors_in(findings), config_check.warnings_in(findings)
    for finding in findings:
        typer.secho(str(finding), fg=typer.colors.RED if finding.level == config_check.ERROR
                    else typer.colors.YELLOW)
    if not findings:
        typer.secho(f"{path}: no problems found.", fg=typer.colors.GREEN)
    else:
        typer.echo(f"\n{path}: {len(errors)} error{'s' * (len(errors) != 1)}, "
                   f"{len(warnings)} warning{'s' * (len(warnings) != 1)}.")
    if errors or (strict and warnings):
        raise typer.Exit(code=1)


@app.command()
def migrate(config: Path = typer.Option(None, "--config", help="Migrate this file instead of the machine's config.")):
    """Bring the config file up to the current format, keeping a .bak copy and the file's comments."""
    from config_file import ConfigFile, ConfigWriteError
    from config_migrations import migrate as run_migrations
    path = _config_path(config)
    try:
        file = ConfigFile(path)
    except Exception as error:
        typer.secho(f"Could not read {path}: {error}", fg=typer.colors.RED)
        raise typer.Exit(code=1)
    if not path.exists():
        typer.secho(f"{path} does not exist.", fg=typer.colors.RED)
        raise typer.Exit(code=1)
    if file.version > CONFIG_VERSION:
        typer.secho(f"{path} is version {file.version}, newer than this release reads ({CONFIG_VERSION}). "
                    "Update Goblin Speaks instead.", fg=typer.colors.RED)
        raise typer.Exit(code=1)
    if file.version == CONFIG_VERSION:
        typer.echo(f"{path} is already at version {CONFIG_VERSION}. Nothing to do.")
        return
    before = file.version
    notes = run_migrations(file)
    try:
        backup = file.save()
    except ConfigWriteError as error:
        typer.secho(str(error), fg=typer.colors.RED)
        raise typer.Exit(code=1)
    typer.echo(f"Migrated {path} from version {before} to {CONFIG_VERSION}.")
    for note in notes:
        typer.echo(f"  {note}")
    if backup:
        typer.echo(f"The previous file is kept as {backup}.")
    typer.echo("The background service needs 'goblin-speaks stop' then 'goblin-speaks start' to read it.")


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

_players = []     # holds the most recently built player, the one to shut down


def _current_player():
    return _players[-1]


def reload_player(old):
    """Shut the old player down, forget the loaded config, and build a new player from the file."""
    old.shutdown()
    from plugin import PluginLoader
    PluginLoader.reload()           # a plugin edited meanwhile is read again
    module = sys.modules.get('config')
    if module is not None:
        module.Config._instance = None
    return load_player()


def check_config_or_stop():
    """The startup check: warnings are printed and the machine goes on; any error stops it, naming each."""
    import config_check
    from config import Config
    findings = config_check.check_data(Config()._config)
    for finding in findings:
        print(finding)
    problems = config_check.errors_in(findings)
    if problems:
        raise ConfigError(f"The config has {len(problems)} error{'s' if len(problems) > 1 else ''} "
                          "(listed above). Fix them in /etc/goblin-speaks/config.yml; "
                          "'goblin-speaks check' lists them again.")


def load_player():
    check_config_or_stop()
    from audio import AudioPlayer
    from sequence import SequencePlayer
    from component_factory import ComponentFactory
    from activator import ActivatorFactory
    from plugin.factory import shut_down_quietly
    activators, components = [], {}
    try:
        activators = ActivatorFactory.create_all()
        components = ComponentFactory.create_all()
        components['audio'] = AudioPlayer()
        player = SequencePlayer(components, activators)
    except BaseException:
        # what was built before the failure still holds its pins; let go, so that a retry can have them
        shut_down_quietly([activator for activator, _ in activators] + list(components.values()))
        raise
    _players[:] = [player]      # only the newest is ever shut down
    return player

if __name__ == "__main__":
    app()