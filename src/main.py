import contextlib
import errno
import io
import os
import signal
import threading
import time
import traceback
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


EXIT_CONFIG = 1     # a problem a restart cannot fix: the launcher stops and shows the reason
EXIT_CRASH = 70     # an unexpected failure: the launcher starts the program again


def _load_player_or_explain(keep_config_errors=False):
    try:
        return load_player()
    except Exception as error:
        if isinstance(error, ConfigError) and not keep_config_errors:
            typer.secho(str(error), fg=typer.colors.RED)
            raise typer.Exit(code=1)
        if isinstance(error, ConfigError) or not _is_busy_error(error):
            raise
        typer.secho("The GPIO pins are already in use.", fg=typer.colors.RED, bold=True)
        typer.echo("Another copy of Goblin Speaks is probably running, such as the background service.\n"
                   "Stop it, then try again:\n\n"
                   "    goblin-speaks stop\n\n"
                   "(Start it again afterwards with 'goblin-speaks start'.)")
        typer.echo(f"\nDetails: {type(error).__name__}: {error}")
        raise typer.Exit(code=1)


def _show_output_as_it_happens():
    """Print each line as it is written. A packaged app ignores PYTHONUNBUFFERED, so when its output goes to a pipe
    (the launcher's log) it would otherwise come out in blocks, and a slow or stuck start-up would leave the log
    ending at some earlier line. Also report a crash inside native code (SDL, pygame) instead of dying silently."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(line_buffering=True)
        except (AttributeError, ValueError, io.UnsupportedOperation):
            pass
    try:
        import faulthandler
        faulthandler.enable()
    except (RuntimeError, ValueError, io.UnsupportedOperation, AttributeError):
        pass


@app.command()
def run():
    """Run the machine: wait for activators and play sequences. Exit codes: 0 stopped on purpose, 1 a problem
    that restarting cannot fix (config, pins), 70 an unexpected crash (the launcher restarts it)."""
    _show_output_as_it_happens()
    _exit_on_signals()
    print_logo(__version__)
    problem = None
    try:
        player = _load_player_or_explain(keep_config_errors=True)
    except (typer.Exit, SystemExit, KeyboardInterrupt):
        raise
    except ValueError as error:     # the config is wrong: run nothing, but let it be fixed from the web page
        typer.secho(str(error), fg=typer.colors.RED)
        problem = getattr(error, 'summary', None) or str(error)
    except BaseException:
        traceback.print_exc()
        print("Goblin Speaks crashed while starting.")
        sys.exit(EXIT_CRASH)
    if problem is None:
        web = _start_web()
    else:
        player, web = _start_idle(problem)
    if problem is not None:
        print("Nothing is loaded. Fix the config on the web page (Config), and saving it starts the machine.")
    elif player.activators:
        print("Ready. Waiting for activation...")
    elif web is not None:
        print("No activators configured yet. Add one from the web page.")
    else:
        print("No activators configured, and no web page to add one. Shutting down...")
        player.shutdown()
        sys.exit(1)
    try:
        _wait_forever()
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        try:
            if web is not None:
                web.stop()
        except Exception as error:      # the pins must still be let go
            print(f"The web page did not stop cleanly: {error}")
        try:
            _current_player().shutdown()    # not `player`: the web page may have reloaded the components
        except Exception:
            traceback.print_exc()
            sys.exit(EXIT_CRASH)

@app.command()
def stats(since: str = typer.Option(None, "--since", help="Count from a date (2026-12-01), a date and time, or "
                                    "a number of days such as 7d."),
          csv: bool = typer.Option(False, "--csv", help="Print every play as CSV instead of the summary."),
          mark: str = typer.Option(None, "--mark", help="Record a moment, for example 'refill' after refilling "
                                   "the cards. The summary counts plays since the last 'refill'.")):
    """Show how many times the machine has played, and since when."""
    from plays import PlayLog, format_stats, parse_since
    try:
        start = parse_since(since) if since else None
    except ValueError as error:
        typer.secho(str(error), fg=typer.colors.RED)
        raise typer.Exit(code=2)
    log = PlayLog(recover=False)
    if not log.enabled:
        typer.secho(f"The play log cannot be opened: {log.path}\n"
                    f"Run this as the goblin user (sudo -u goblin goblin-speaks stats), or set GOBLIN_DATA_DIR.",
                    fg=typer.colors.RED)
        raise typer.Exit(code=1)
    if mark:
        log.mark(mark)
        typer.echo(f"Marked '{mark}'.")
    if csv:
        sys.stdout.write(log.csv(start))
    else:
        typer.echo(format_stats(log.stats(start)))
    log.close()


@app.command("web-password")
def web_password():
    """Set the password for the web page. Then set web.auth: password in the config."""
    from config_file import ConfigFile, ConfigWriteError
    from web.auth import hash_password
    first = typer.prompt("New password", hide_input=True)
    if len(first) < 8:
        typer.secho("Use at least 8 characters.", fg=typer.colors.RED)
        raise typer.Exit(code=1)
    if first != typer.prompt("Again", hide_input=True):
        typer.secho("The two did not match. Nothing was changed.", fg=typer.colors.RED)
        raise typer.Exit(code=1)
    try:
        file = ConfigFile()
        file.set("web", "password_hash", hash_password(first))
        file.save()
    except (ConfigWriteError, Exception) as error:
        typer.secho(f"Could not save it: {error}", fg=typer.colors.RED)
        raise typer.Exit(code=1)
    typer.echo("Password saved (as a hash; the password itself is not kept).")
    if str(ConfigFile().values("web").get("auth", "none")) != "password":
        typer.echo("The page does not ask for it yet. Set this in the config:\n\n  web:\n    auth: password\n")
    typer.echo("Restart the machine to apply it: goblin-speaks stop, then goblin-speaks start.")


def _wait_forever():
    """Sleep until SIGTERM, SIGHUP or Ctrl+C ends the program. Not signal.pause(): that returns on any signal a
    library has a handler for, such as the one for a finished child process (the play log asks timedatectl the
    time), and the machine would quietly shut down."""
    while True:
        time.sleep(3600)


def _start_idle(problem):
    """A machine with nothing loaded and its web page. Without the page there is no way to fix anything from here,
    so stop, as a restart would change nothing."""
    import safe_mode
    player = safe_mode.IdlePlayer(problem)
    _players[:] = [player]
    web = None
    try:
        safe_mode.keep_web_protected()
        web = _start_web()
    except ValueError as error:
        print(f"The web page is not started: {error}.")
    if web is None:
        typer.secho("Fix the config; 'goblin-speaks check' looks for mistakes.", fg=typer.colors.RED)
        sys.exit(EXIT_CONFIG)
    return player, web

def _start_web():
    """The web page, unless web.enabled is false. A port that is taken or any other trouble is a warning, never
    a reason for the machine not to run."""
    try:
        from web import start_web
        return start_web(_current_player, reload_player)
    except Exception as error:
        print(f"The web page could not start: {type(error).__name__}: {error}")
        return None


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
    if config is None:
        _safety_backup("migrate")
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
def logs(lines: int = typer.Option(100, "--lines", "-n", help="How many of the latest lines to show; 0 shows the whole log."),
         follow: bool = typer.Option(False, "--follow", "-f", help="Keep showing new lines (Ctrl+C to stop)."),
         path: bool = typer.Option(False, "--path", help="Print where the log file is, and nothing else.")):
    """Show the latest lines of the machine's log: the launcher's and the application's output, with times."""
    import logs as log_file
    where = log_file.log_path()
    if path:
        typer.echo(where)
        return
    if not where.is_file():
        typer.secho(f"There is no log file at {where}. The machine writes one when it is started by its service "
                    "(goblin.service or 'goblin-speaks start'); a run from a terminal only prints to the screen.",
                    fg=typer.colors.YELLOW)
        raise typer.Exit(code=1)
    for line in log_file.last_lines(where, lines):
        typer.echo(line)
    if follow:
        try:
            log_file.follow(where, typer.echo)
        except KeyboardInterrupt:
            pass


def _safety_backup(reason):
    """Config and play log, kept in the backup folder before something changes the machine."""
    from backup import Locations, auto_backup
    path = auto_backup(Locations.current(), reason)
    if path:
        typer.echo(f"Saved a backup first: {path}")


@app.command()
def update(version: str = typer.Option(None, "--version", help="Install this release, such as v1.2.3, "
                                       "newer or older. See --list."),
           previous: bool = typer.Option(False, "--previous", help="Go back to the release installed before this one."),
           list_releases: bool = typer.Option(False, "--list", help="Show the releases that can be installed."),
           yes: bool = typer.Option(False, "--yes", "-y", help="Do not ask before installing a named release.")):
    """
    Installs the newest release of the configured channel (or the one update.pin names) and restarts the service.
    """
    perform_update(version=version, previous=previous, yes=yes, list_only=list_releases)


@app.command()
def backup(destination: Path = typer.Argument(None, help="A folder, or a .zip file name. Default: ~/backups."),
           no_sounds: bool = typer.Option(False, "--no-sounds", help="Leave the sound files out; they can be large.")):
    """Save the config, sounds, plugins and play log in one zip file."""
    from backup import BackupError, Locations, create_backup
    loc = Locations.current()
    try:
        path = create_backup(loc, destination, sounds=not no_sounds)
    except (BackupError, OSError) as error:
        typer.secho(f"The backup failed: {error}", fg=typer.colors.RED)
        raise typer.Exit(code=1)
    typer.echo(f"Saved {path}  ({path.stat().st_size / 1_000_000:.1f} MB)")
    typer.echo("Copy it off this machine (scp, a USB stick) so a dead SD card cannot take it too.")


@app.command()
def restore(archive: Path = typer.Argument(..., help="A backup made by 'goblin-speaks backup'."),
            only: list[str] = typer.Option(None, "--only", help="Restore just this part: config, sounds, plugins "
                                           "or data. Repeat for several."),
            yes: bool = typer.Option(False, "--yes", "-y", help="Do not ask first.")):
    """Put a backup back: checks it, saves the current files first, stops the machine, replaces, starts it again."""
    from backup import PARTS, BackupError, Locations, auto_backup, describe, open_backup
    from backup import restore as restore_files
    bad = [part for part in (only or []) if part not in PARTS]
    if bad:
        typer.secho(f"--only takes {', '.join(PARTS)}, not '{bad[0]}'.", fg=typer.colors.RED)
        raise typer.Exit(code=2)
    loc = Locations.current()
    try:
        found = open_backup(archive)
    except BackupError as error:
        typer.secho(str(error), fg=typer.colors.RED)
        raise typer.Exit(code=1)
    manifest = found.manifest
    typer.echo(f"Backup from {manifest.get('created', '?')} on {manifest.get('host', '?')}, "
               f"Goblin Speaks {manifest.get('app_version', '?')}, config version {manifest.get('config_version')}.")
    typer.echo("It would replace:")
    rows = describe(found, loc, only)
    if not rows:
        typer.secho("The backup holds none of the parts asked for.", fg=typer.colors.RED)
        raise typer.Exit(code=1)
    for part, in_backup, now in rows:
        typer.echo(f"  {part:<8} {now} file(s) here now  ->  {in_backup} file(s) from the backup")
    if not yes and not typer.confirm("Replace them?", default=False):
        typer.echo("Nothing was changed.")
        raise typer.Exit(code=1)
    if service.running_elsewhere() and service.inside_session():
        typer.secho("This terminal is the background service's own tmux session. Leave it (Ctrl+B then D) "
                    "and run the restore from a normal shell.", fg=typer.colors.RED)
        raise typer.Exit(code=1)
    saved = auto_backup(loc, "restore")
    if saved:
        typer.echo(f"Saved a backup of the current state first: {saved}")
    was_running = service.service_running()
    if service.running_elsewhere():
        service.stop()
    failed = False
    try:
        for note in restore_files(found, loc, only=set(only) if only else None):
            typer.echo(note)
    except (BackupError, OSError, ValueError) as error:
        failed = True
        typer.secho(f"The restore failed: {error}", fg=typer.colors.RED)
    finally:
        if was_running:         # also after an interrupt: do not leave the machine off
            try:
                if yes or typer.confirm("The background service was stopped. Start it again?", default=True):
                    service.start()
            except (typer.Abort, typer.Exit):
                pass
    if failed:
        raise typer.Exit(code=1)
    typer.echo("Done.")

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
    if getattr(old, 'plays', None) is not None:
        old.plays.close()           # the new player opens its own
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
        error = ConfigError(f"The config has {len(problems)} error{'s' if len(problems) > 1 else ''} "
                            "(listed above). Fix them in /etc/goblin-speaks/config.yml; "
                            "'goblin-speaks check' lists them again.")
        error.summary = "; ".join(str(problem) for problem in problems)
        raise error


def load_player():
    check_config_or_stop()
    from audio import AudioPlayer
    from sequence import SequencePlayer
    from component_factory import ComponentFactory
    from activator import ActivatorFactory
    from plugin.factory import shut_down_quietly
    from plays import PlayLog
    activators, components, audio = [], {}, None
    try:
        activators = ActivatorFactory.create_all()
        components = ComponentFactory.create_all()
        audio = AudioPlayer()
        player = SequencePlayer(components, activators, plays=PlayLog(), audio=audio)
    except BaseException:
        # what was built before the failure still holds its pins; let go, so that a retry can have them
        shut_down_quietly([activator for activator, _ in activators] + list(components.values()) + [audio])
        raise
    _players[:] = [player]      # only the newest is ever shut down
    return player

if __name__ == "__main__":
    app()