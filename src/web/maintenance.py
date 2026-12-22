"""Backups, restore, play counts and updates for the web page."""
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import backup as backup_module
import update as update_module
import typer
from plays import PlayLog, data_dir
from .controller import WebError

BACKUP_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._~-]*\.zip")
MAX_BACKUP_UPLOAD = 1 << 30         # 1 GiB
UPDATE_LOG = "update.log"
PENDING_SECONDS = 600           # an uploaded backup that is not confirmed in 10 minutes is forgotten


class Maintenance:
    def __init__(self, controller, settings=None):
        self.c = controller
        self.settings = settings
        self._pending = {}              # token -> (path, Backup, keep, time): one backup waiting for confirmation
        self._lock = threading.Lock()

    # -- play counts -----------------------------------------------------------------------------------
    def _plays(self):
        plays = getattr(self.c.player, "plays", None)
        if plays is None:
            raise WebError("The play log is not running.", 404)
        return plays

    def stats(self, since=None):
        return self._plays().stats(since)

    def mark(self, label):
        label = str(label or "").strip()[:60]
        if not label:
            raise WebError("Give the mark a name, such as refill.")
        self._plays().mark(label)
        return {"ok": True}

    def csv(self):
        return self._plays().csv()

    # -- backups ---------------------------------------------------------------------------------------
    def _folders(self):
        loc = backup_module.Locations.current()
        return {"saved": Path.home() / "backups", "automatic": loc.backups}

    def list_backups(self):
        found = []
        for kind, folder in self._folders().items():
            if folder.is_dir():
                for path in sorted(folder.glob("*.zip"), key=lambda p: p.stat().st_mtime, reverse=True):
                    found.append({"name": path.name, "kind": kind, "bytes": path.stat().st_size,
                                  "modified": path.stat().st_mtime})
        return {"backups": found}

    def create_backup(self, sounds=True):
        loc = backup_module.Locations.current()
        try:
            path = backup_module.create_backup(loc, self._folders()["saved"], sounds=bool(sounds))
        except (backup_module.BackupError, OSError) as error:
            raise WebError(f"The backup failed: {error}", 500)
        print(f"Backup saved from the web page: {path}")
        return {"name": path.name, "kind": "saved"}

    def backup_path(self, kind, name):
        folder = self._folders().get(kind)
        if folder is None or not BACKUP_NAME.fullmatch(name or ""):
            raise WebError("There is no such backup.", 404)
        path = folder / name
        if not path.is_file():
            raise WebError("There is no such backup.", 404)
        return path

    def stage_upload(self, body_file, length):
        """Keep an uploaded backup in a scratch file and say what restoring it would do."""
        if length > MAX_BACKUP_UPLOAD:
            raise WebError("The backup is larger than 1 GB.", 413)
        handle, temp = tempfile.mkstemp(prefix="goblin-upload-", suffix=".zip")
        try:
            with os.fdopen(handle, "wb") as out:
                left = length
                while left > 0:             # the connection stays open, so read exactly what was announced
                    chunk = body_file.read(min(left, 1 << 20))
                    if not chunk:
                        raise WebError("The upload was cut short.")
                    out.write(chunk)
                    left -= len(chunk)
            return self._stage(Path(temp))
        except BaseException:
            Path(temp).unlink(missing_ok=True)
            raise

    def stage_saved(self, kind, name):
        return self._stage(self.backup_path(kind, name), keep=True)

    def _stage(self, path, keep=False):
        try:
            found = backup_module.open_backup(path)
        except backup_module.BackupError as error:
            if not keep:
                path.unlink(missing_ok=True)
            raise WebError(str(error))
        loc = backup_module.Locations.current()
        token = secrets.token_urlsafe(16)
        with self._lock:
            for old_path, _, old_keep, _ in self._pending.values():     # only the newest stays
                if not old_keep:
                    old_path.unlink(missing_ok=True)
            self._pending = {token: (path, found, keep, time.monotonic())}
        manifest = found.manifest
        return {"token": token, "created": manifest.get("created"), "host": manifest.get("host"),
                "app_version": manifest.get("app_version"), "allow_plugins": self._plugins_allowed(),
                "parts": [{"part": p, "in_backup": a, "now": b} for p, a, b in backup_module.describe(found, loc)]}

    def _plugins_allowed(self):
        """Plugins are code that the machine runs. Without a password anyone on the network could send some."""
        return self.settings is None or self.settings.auth == "password"

    def restore(self, token, only=None):
        self.c._guard()
        with self._lock:
            held = self._pending.get(token)
            if held is not None and time.monotonic() - held[3] > PENDING_SECONDS:
                self._pending.pop(token)
                if not held[2]:
                    held[0].unlink(missing_ok=True)
                held = None
            elif held is not None:
                self._pending.pop(token)
        if held is None:
            raise WebError("That backup is no longer waiting. Choose it again.", 404)
        path, found, keep, _ = held
        loc = backup_module.Locations.current()
        try:
            parts = set(only) if only else None
            if parts and parts - set(backup_module.PARTS):
                raise WebError("Unknown part.")
            if "plugins" in (parts or set(found.manifest.get("parts", []))) and not self._plugins_allowed():
                raise WebError("Plugins are code the machine would run, so they are only restored from this page "
                               "when a password is set (web.auth: password). Untick plugins, or restore from a "
                               "terminal with 'goblin-speaks restore'.", 403)
            with self.c.exclusive():
                self.c.shutdown_wait()
                saved = backup_module.auto_backup(loc, "restore")
                if saved:
                    print(f"Saved the current config, sounds, plugins and play log first: {saved}")
                try:
                    for note in backup_module.restore(found, loc, only=parts):
                        print(note)
                except backup_module.BackupError as error:
                    raise WebError(str(error))
                except OSError as error:
                    raise WebError(f"The restore failed: {error}", 500)
                result = self.c.reload(None)
        finally:
            if not keep:
                path.unlink(missing_ok=True)
        result["message"] = "Restored. " + result.get("message", "")
        return result

    # -- updates ---------------------------------------------------------------------------------------
    def releases(self):
        try:
            releases = update_module.fetch_releases()
        except ConnectionError as error:
            raise WebError(str(error), 502)
        try:
            previous = update_module.previous_version()
        except ValueError:
            previous = None
        return {"installed": update_module.installed_version(), "previous": previous,
                "releases": [r for r in releases if r["has_deb"]]}

    def update_log(self):
        try:
            return {"text": (data_dir() / UPDATE_LOG).read_text()[-20000:]}
        except OSError:
            return {"text": ""}

    @staticmethod
    def _update_running():
        try:
            result = subprocess.run(["systemctl", "is-active", "goblin-update"], capture_output=True, text=True,
                                    timeout=10)
        except (OSError, subprocess.SubprocessError):
            return False
        return str(getattr(result, "stdout", "")).strip() == "active"

    def start_update(self, version=None, previous=False):
        """Run the installer in its own systemd unit, so that it survives the service restart it causes.
        Needs the account to use sudo without a password; says so if not."""
        channel = update_module.update_channel()
        target = None
        if previous:
            target = update_module.previous_version()
            if not target:
                raise WebError("There is no earlier version in this machine's install log.")
        elif version:
            try:
                target = update_module.normalize_version(version)
            except ValueError as error:
                raise WebError(str(error))
        else:
            try:
                target = update_module.update_pin()
            except typer.Exit:
                raise WebError("update.pin in the config is not a release name.")
        if self._update_running():
            raise WebError("An update is already running. Wait for it to finish.", 409)
        if target and not update_module.cached_deb(target):
            try:
                known = {r["tag"] for r in update_module.fetch_releases() if r["has_deb"]}
            except ConnectionError as error:
                raise WebError(str(error), 502)
            if target not in known:
                raise WebError(f"There is no release {target} with a package.")
        script = update_module.INSTALLED_SETUP
        if not os.path.isfile(script):
            raise WebError("The installer is not on this machine yet. Run 'goblin-speaks update' once from a terminal.")
        log = data_dir() / UPDATE_LOG
        loc = backup_module.Locations.current()
        backup_module.auto_backup(loc, "update")
        env = [f"GOBLIN_CHANNEL={channel}"] + ([f"GOBLIN_VERSION={target}"] if target else [])
        command = ["sudo", "-n", "systemd-run", "--unit=goblin-update", "--collect",
                   f"--property=StandardOutput=file:{log}", f"--property=StandardError=file:{log}",
                   "env", *env, "bash", script]
        try:
            with open(log, "a") as handle:
                handle.write(f"\n--- Update to {target or channel} started from the web page.\n")
        except OSError:
            pass
        result = subprocess.run(command, capture_output=True, text=True, env=update_module._clean_env(), timeout=30)
        if result.returncode != 0:
            raise WebError("The update could not be started from here: the goblin account needs permission to "
                           "use sudo without a password. Run 'goblin-speaks update' from a terminal instead. "
                           f"({result.stderr.strip()[:200]})", 501)
        print(f"Update to {target or channel} started from the web page. The machine restarts when it finishes.")
        return {"ok": True, "target": target or channel}
