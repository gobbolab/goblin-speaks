"""Start and stop the machine's tmux session, the same one goblin.service uses."""
import getpass
import subprocess
import time

import typer

from update import _clean_env

SESSION = 'goblin'
USER = 'goblin'
LAUNCHER = '/home/goblin/goblin-speaks/launcher.sh'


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
    if 'no server running' in result.stderr or "can't find session" in result.stderr:
        return False
    typer.secho(f"Could not check the session: {result.stderr.strip() or 'exit code ' + str(result.returncode)}",
                fg=typer.colors.RED)
    raise typer.Exit(code=1)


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


def stop():
    if not _running():
        typer.echo("Goblin Speaks is not running.")
        return

    result = _tmux('kill-session', '-t', SESSION)
    if result.returncode != 0:
        typer.secho(f"Could not stop: {result.stderr.strip()}", fg=typer.colors.RED)
        raise typer.Exit(code=1)
    typer.echo("Goblin Speaks stopped.")
