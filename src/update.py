import os
import subprocess
import sys
import tempfile
import typer

def _clean_env():
    """Return an environment with PyInstaller's LD_LIBRARY_PATH undone."""
    env = os.environ.copy()
    orig = env.pop("LD_LIBRARY_PATH_ORIG", None)
    if orig is not None:
        env["LD_LIBRARY_PATH"] = orig
    else:
        env.pop("LD_LIBRARY_PATH", None)
    return env

CHANNELS = ('stable', 'prerelease')
SETUP_URL = "https://raw.githubusercontent.com/gobbolab/goblin-speaks/main/linux/setup.sh"


def update_channel():
    """The release channel from the config's update.channel: stable unless set to prerelease."""
    from config import Config
    channel = str(Config().get('update.channel', 'stable')).strip().lower()
    if channel not in CHANNELS:
        typer.secho(f"update.channel must be 'stable' or 'prerelease', not '{channel}'. Fix it in "
                    "/etc/goblin-speaks/config.yml.", fg=typer.colors.RED)
        raise typer.Exit(code=1)
    return channel


def perform_update():
    """
    Pulls the latest release of the configured channel and runs the bash installer.
    """
    channel = update_channel()
    typer.secho(f"Starting update process ({channel} releases)...", fg=typer.colors.CYAN)

    # Download the whole installer first. Piping curl into bash would run a script cut short by a dropped
    # connection, and (without -f) an error page, as if it were the installer.
    handle = tempfile.NamedTemporaryFile(prefix="goblin-setup-", suffix=".sh", delete=False)
    handle.close()
    try:
        subprocess.run(["curl", "-fsSL", "-o", handle.name, SETUP_URL], check=True, env=_clean_env())
        subprocess.run(["sudo", f"GOBLIN_CHANNEL={channel}", "bash", handle.name], check=True, env=_clean_env())

        typer.secho("Update successfully applied!", fg=typer.colors.GREEN)

        # Gracefully exit so systemd/tmux can restart the process
        sys.exit(0)

    except subprocess.CalledProcessError as e:
        step = "Downloading the update script" if e.cmd[0] == "curl" else "The update script"
        typer.secho(f"{step} failed with exit code {e.returncode}.", fg=typer.colors.RED)
        raise typer.Exit(code=1)
    finally:
        os.unlink(handle.name)