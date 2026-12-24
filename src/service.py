"""Start and stop the machine's tmux session, the same one goblin.service uses."""
import getpass
import os
import signal
import subprocess
import time
from pathlib import Path

import typer

from update import _clean_env

SESSION = 'goblin'
USER = 'goblin'
LAUNCHER = '/home/goblin/goblin-speaks/launcher.sh'
PROC = Path('/proc')
STOP_TIMEOUT_S = 8      # longer than the app's own forced exit


def _tmux(*args):
    command = ['tmux', *args]
    if getpass.getuser() != USER:
        command = ['sudo', '-u', USER, *command]    # the session belongs to the goblin user
    env = _clean_env()
    # the session runs this same packaged app, which must not inherit our runtime state
    env['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
    try:
        return subprocess.run(command, env=env, capture_output=True, text=True)
    except FileNotFoundError as error:
        typer.secho(f"Could not run {command[0]}: {error}", fg=typer.colors.RED)
        raise typer.Exit(code=1)


def _running():
    result = _tmux('has-session', '-t', SESSION)
    if result.returncode == 0:
        return True
    # tmux exits 1 for "no session" and "no server"; anything else (sudo refused, tmux missing) is an error
    if 'no server running' in result.stderr or "can't find session" in result.stderr \
            or ('error connecting to' in result.stderr and 'No such file or directory' in result.stderr):   # none since boot
        return False
    typer.secho(f"Could not check the session: {result.stderr.strip() or 'exit code ' + str(result.returncode)}",
                fg=typer.colors.RED)
    raise typer.Exit(code=1)


def service_running():
    """True if the background session is up. False too when that cannot be told (no tmux, for example)."""
    try:
        return _running()
    except (typer.Exit, OSError):
        return False


def inside_session():
    """True when this process runs in the service's own tmux session, which stopping the service would end."""
    if not os.environ.get('TMUX'):
        return False
    try:
        result = subprocess.run(['tmux', 'display-message', '-p', '#S'], capture_output=True, text=True,
                                env=_clean_env())
    except OSError:
        return False
    return result.returncode == 0 and result.stdout.strip() == SESSION


def start():
    if _running():
        typer.echo("Goblin Speaks is already running.")
        return

    result = _tmux('new-session', '-d', '-s', SESSION, '/bin/bash', LAUNCHER)
    if result.returncode != 0:
        typer.secho(f"Could not start: {result.stderr.strip()}", fg=typer.colors.RED)
        raise typer.Exit(code=1)

    time.sleep(3)   # the session closes if the app exits, e.g. on a config error
    if not _running():
        typer.secho("Goblin Speaks started and then exited. Check the config; "
                    "'goblin-speaks run' shows the error.", fg=typer.colors.RED)
        raise typer.Exit(code=1)
    typer.echo("Goblin Speaks is running. Watch it with 'tmux a' as goblin; Ctrl+B then D to leave.")


def _ancestors():
    """This process's parents: a packaged app may run as a launcher process around the real one."""
    found, pid = set(), os.getpid()
    while pid > 1:
        try:
            stat = (PROC / str(pid) / 'stat').read_text()
        except OSError:
            break
        pid = int(stat.rsplit(')', 1)[1].split()[1])      # the field after the state is the parent's pid
        found.add(pid)
    return found


def running_elsewhere():
    """PIDs of other 'goblin-speaks run' and 'menu' processes, such as the background service."""
    return _leftovers()


def _leftovers():
    """PIDs of other 'goblin-speaks run' and 'menu' processes, whoever started them."""
    found = []
    mine = _ancestors() | {os.getpid()}
    for entry in PROC.glob('[0-9]*'):
        try:
            args = (entry / 'cmdline').read_bytes().decode(errors='replace').split('\0')
        except OSError:         # it ended while we were looking
            continue
        command = next((a for a in args[1:] if a and not a.startswith('-')), None)    # the first word after the program
        if os.path.basename(args[0]) == 'goblin-speaks' and command in ('run', 'menu') \
                and int(entry.name) not in mine:
            found.append(int(entry.name))
    return found


def _signal(pid, signum):
    try:
        os.kill(pid, signum)
    except ProcessLookupError:
        pass
    except PermissionError:     # started by another user
        subprocess.run(['sudo', 'kill', f'-{int(signum)}', str(pid)])


def _wait_for_exit(seconds):
    end = time.monotonic() + seconds
    while (pids := _leftovers()) and time.monotonic() < end:
        time.sleep(0.2)
    return pids


def _end_leftovers():
    """End processes outside the tmux session, which would keep the GPIO pins claimed. True if there were any."""
    pids = _leftovers()
    if not pids:
        return False
    typer.echo(f"Ending Goblin Speaks processes still running: {', '.join(map(str, pids))}")
    for pid in pids:
        _signal(pid, signal.SIGTERM)
        _signal(pid, signal.SIGCONT)    # a suspended process (Ctrl+Z) cannot act on SIGTERM until resumed
    stuck = _wait_for_exit(STOP_TIMEOUT_S)
    for pid in stuck:
        _signal(pid, signal.SIGKILL)
    if stuck:
        typer.secho("Had to force them to quit. Check that the motors are not still powered (warm or holding).",
                    fg=typer.colors.YELLOW)
        if _wait_for_exit(2):
            typer.secho("Could not end them. Rebooting will clear it.", fg=typer.colors.RED)
            raise typer.Exit(code=1)
    return True


def stop():
    was_running = _running()
    if was_running:
        result = _tmux('kill-session', '-t', SESSION)
        if result.returncode != 0:
            typer.secho(f"Could not stop: {result.stderr.strip()}", fg=typer.colors.RED)
            raise typer.Exit(code=1)
        _wait_for_exit(STOP_TIMEOUT_S)      # let the session's own app finish shutting down

    if _end_leftovers() or was_running:
        typer.echo("Goblin Speaks stopped.")
    else:
        typer.echo("Goblin Speaks is not running.")
