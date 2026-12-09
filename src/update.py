import os
import subprocess
import sys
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

    # the channel is one of two fixed words, so it is safe to put in the command
    install_cmd = ("curl -sL https://raw.githubusercontent.com/gobbolab/goblin-speaks/main/linux/setup.sh"
                   f" | sudo GOBLIN_CHANNEL={channel} bash")

    try:
        subprocess.run(install_cmd, shell=True, check=True, env=_clean_env())
        
        typer.secho("Update successfully applied!", fg=typer.colors.GREEN)
        
        # Gracefully exit so systemd/tmux can restart the process
        sys.exit(0)
        
    except subprocess.CalledProcessError as e:
        typer.secho(f"The update script failed with exit code {e.returncode}.", fg=typer.colors.RED)
        raise typer.Exit(code=1)