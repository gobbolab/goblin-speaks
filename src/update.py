import json
import os
import re
import subprocess
import sys
import tempfile
import typer
import urllib.error
import urllib.request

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
INSTALLED_SETUP = "/opt/goblin-speaks/setup.sh"     # shipped in the package, so already on a machine that has it
SETUP_URL = "https://raw.githubusercontent.com/gobbolab/goblin-speaks/main/linux/setup.sh"


def update_channel():
    """The release channel from the config's update.channel: stable unless set to prerelease."""
    from config import Config, ConfigError
    try:
        config = Config()
    except ConfigError as error:
        typer.secho(str(error), fg=typer.colors.RED)
        raise typer.Exit(code=1)
    channel = str(config.get('update.channel', 'stable')).strip().lower()
    if channel not in CHANNELS:
        typer.secho(f"update.channel must be 'stable' or 'prerelease', not '{channel}'. Fix it in "
                    "/etc/goblin-speaks/config.yml.", fg=typer.colors.RED)
        raise typer.Exit(code=1)
    return channel


REPO = "gobbolab/goblin-speaks"
RELEASES_API = f"https://api.github.com/repos/{REPO}/releases?per_page=30"
VERSION_PATTERN = re.compile(r"v?\d[\w.+~-]*")


def normalize_version(text):
    """'1.2.3' and 'v1.2.3' both mean the tag v1.2.3."""
    text = str(text).strip()
    if not VERSION_PATTERN.fullmatch(text):
        raise ValueError(f"'{text}' is not a version. Use a release name such as v1.2.3 (see 'goblin-speaks update --list').")
    return text if text.startswith("v") else f"v{text}"


def _key(tag):
    return tuple(int(n) for n in re.findall(r"\d+", tag))


def update_pin():
    """The release that update.pin holds the machine to, or None."""
    from config import Config
    pin = Config().get('update.pin')
    if pin in (None, ""):
        return None
    try:
        return normalize_version(pin)
    except ValueError as error:
        typer.secho(f"update.pin: {error}", fg=typer.colors.RED)
        raise typer.Exit(code=1)


def fetch_releases():
    """The newest releases from GitHub: [{'tag', 'prerelease', 'date', 'has_deb'}], newest first."""
    request = urllib.request.Request(RELEASES_API, headers={"User-Agent": "goblin-speaks",
                                                            "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            data = json.load(response)
    except (urllib.error.URLError, OSError, ValueError) as error:
        raise ConnectionError(f"Could not read the release list from GitHub: {error}")
    return [{"tag": r["tag_name"], "prerelease": bool(r.get("prerelease")), "date": (r.get("published_at") or "")[:10],
             "has_deb": any(a.get("name", "").endswith(".deb") for a in r.get("assets", []))}
            for r in data if not r.get("draft")]


def newest_release(channel):
    """The release 'goblin-speaks update' would take on this channel, or None if the channel has none.
    Stable asks GitHub the same question setup.sh does, so an old stable release is not missed among newer builds."""
    if channel != "stable":
        return next((r["tag"] for r in fetch_releases() if r["has_deb"]), None)
    request = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases/latest",
                                     headers={"User-Agent": "goblin-speaks", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.load(response)["tag_name"]
    except urllib.error.HTTPError as error:
        if error.code == 404:       # nothing has been marked stable
            return None
        raise ConnectionError(f"Could not read the release list from GitHub: {error}")
    except (urllib.error.URLError, OSError, ValueError, KeyError) as error:
        raise ConnectionError(f"Could not read the release list from GitHub: {error}")


def is_newer(version, than):
    return _key(version) > _key(than)


def installed_version():
    from version import __version__
    return __version__ if re.fullmatch(VERSION_PATTERN, __version__ or "") else None


def versions_log_path():
    from plays import data_dir
    return data_dir() / "versions.log"


def installed_history():
    """Versions this machine has had installed, oldest first, from the log the package writes on every install."""
    try:
        lines = versions_log_path().read_text().splitlines()
    except OSError:
        return []
    versions = []
    for line in lines:
        parts = line.split()
        if len(parts) >= 2:
            try:
                versions.append(normalize_version(parts[1]))
            except ValueError:      # 'unknown', or a version written some other way: not a release to go back to
                pass
    return versions


def previous_version():
    """The release before the current one, from the install log."""
    current = installed_version()
    for version in reversed(installed_history()):
        if version != current:
            return version
    return None


def cached_deb(tag):
    from plays import data_dir
    cache = os.environ.get("GOBLIN_CACHE_DIR") or "/var/cache/goblin-speaks"
    path = os.path.join(cache, f"goblin-speaks_{tag.lstrip('v')}_arm64.deb")
    return path if os.path.isfile(path) else None


def list_releases(channel):
    try:
        releases = fetch_releases()
    except ConnectionError as error:
        typer.secho(str(error), fg=typer.colors.RED)
        raise typer.Exit(code=1)
    current, pin = installed_version(), update_pin()
    typer.echo(f"Releases ({channel} channel; installed: {current or 'a development build'}"
               + (f", pinned to {pin}" if pin else "") + "):")
    shown = 0
    for release in releases:
        if not release["has_deb"]:
            continue
        shown += 1
        marks = [m for m, on in (("installed", release["tag"] == current), ("pinned", release["tag"] == pin),
                                 ("pre-release", release["prerelease"]),
                                 ("on this machine", bool(cached_deb(release["tag"])))) if on]
        typer.echo(f"  {release['tag']:<12} {release['date']}  {', '.join(marks)}")
    if not shown:
        typer.echo("  none found")
    typer.echo("\nInstall one with: goblin-speaks update --version <name>")


def _setup_script(downloaded):
    script = INSTALLED_SETUP
    if not os.path.isfile(script):
        handle = tempfile.NamedTemporaryFile(prefix="goblin-setup-", suffix=".sh", delete=False)
        handle.close()
        script = handle.name
        downloaded.append(script)
        subprocess.run(["curl", "-fsSL", "-o", script, SETUP_URL], check=True, env=_clean_env())
    return script


def perform_update(version=None, previous=False, yes=False, list_only=False):
    """
    Installs a release with the bash installer: the newest of the configured channel, the one update.pin holds
    the machine to, a named version, or the one installed before this.
    """
    channel = update_channel()
    if list_only:
        list_releases(channel)
        return
    target = None
    if previous:
        target = previous_version()
        if not target:
            typer.secho("There is no earlier version in this machine's install log "
                        f"({versions_log_path()}).", fg=typer.colors.RED)
            raise typer.Exit(code=1)
    elif version:
        try:
            target = normalize_version(version)
        except ValueError as error:
            typer.secho(str(error), fg=typer.colors.RED)
            raise typer.Exit(code=1)
    else:
        target = update_pin()
        if target:
            typer.echo(f"Pinned to {target} by update.pin in the config. "
                       "Use --version to install another one, or remove the pin.")

    if target:
        if not cached_deb(target):          # a copy kept on the machine needs no network
            try:
                known = {r["tag"] for r in fetch_releases() if r["has_deb"]}
            except ConnectionError as error:
                typer.secho(str(error), fg=typer.colors.RED)
                raise typer.Exit(code=1)
            if target not in known:
                typer.secho(f"There is no release {target} with a package. See 'goblin-speaks update --list'.",
                            fg=typer.colors.RED)
                raise typer.Exit(code=1)
        current = installed_version() or "this build"
        typer.echo(f"{current} -> {target}")
        if not yes and not typer.confirm("Install it?", default=False):
            typer.echo("Nothing was changed.")
            raise typer.Exit(code=1)
        if current != "this build" and _key(target) < _key(current):
            typer.echo("Going back to an older release. A config saved by a newer one may not be read by it; "
                       "'goblin-speaks check' tells you.")

    from backup import Locations, auto_backup
    saved = auto_backup(Locations.current(), "update")
    if saved:
        typer.echo(f"Saved a backup first: {saved}")
    typer.secho(f"Starting update process ({target or channel + ' releases'})...", fg=typer.colors.CYAN)

    # Use the installer that came with the installed package. A machine from before that falls back to
    # downloading it, in full first: piping curl into bash would run a script cut short by a dropped
    # connection, and (without -f) an error page, as if it were the installer.
    downloaded = []
    try:
        script = _setup_script(downloaded)
        env = ["sudo", "env", f"GOBLIN_CHANNEL={channel}"]
        if target:
            env.append(f"GOBLIN_VERSION={target}")
        subprocess.run([*env, "bash", script], check=True, env=_clean_env())

        typer.secho("Update successfully applied!", fg=typer.colors.GREEN)

        # Gracefully exit so systemd/tmux can restart the process
        sys.exit(0)

    except subprocess.CalledProcessError as e:
        step = "Downloading the update script" if e.cmd[0] == "curl" else "The update script"
        typer.secho(f"{step} failed with exit code {e.returncode}.", fg=typer.colors.RED)
        raise typer.Exit(code=1)
    finally:
        for path in downloaded:
            os.unlink(path)
