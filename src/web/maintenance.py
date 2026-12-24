"""Backups, restore, play counts and the release check for the web page."""
import os
import re
import secrets
import shutil
import tempfile
import threading
import time
from pathlib import Path

import backup as backup_module
import update as update_module
import config as config_module
from config_file import ConfigChangedError, ConfigFile, fingerprint
from plays import PlayLog
from .controller import WebError

BACKUP_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._~-]*\.zip")
MAX_BACKUP_UPLOAD = 1 << 30         # 1 GiB
CHECK_SECONDS = 900             # how long a release check is remembered; GitHub limits how often it can be asked
PENDING_SECONDS = 600           # an uploaded backup that is not confirmed in 10 minutes is forgotten


class Maintenance:
    def __init__(self, controller, settings=None):
        self.c = controller
        self.settings = settings
        self._pending = {}              # token -> (path, Backup, keep, time): one backup waiting for confirmation
        self._lock = threading.Lock()
        self._newest = {}               # channel -> (tag or None, time)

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
    # The page only says whether there is a newer release; installing is 'goblin-speaks update' in a terminal.
    def _update_settings(self):
        """(channel, pin) as the config file says now, which is what the next update will read."""
        try:
            values = ConfigFile(self.c.config_path).values("update")
        except Exception as error:
            raise WebError(f"The config file cannot be read: {error}", 500)
        channel = str(values.get("channel") or "stable").strip().lower()
        if channel not in update_module.CHANNELS:
            raise WebError(f"update.channel must be 'stable' or 'prerelease', not '{channel}'.")
        pin = values.get("pin")
        try:
            return channel, update_module.normalize_version(pin) if pin not in (None, "") else None
        except ValueError:
            raise WebError("update.pin in the config is not a release name.")

    def update_status(self, refresh=False):
        channel, pin = self._update_settings()
        installed = update_module.installed_version()
        status = {"channel": channel, "pin": pin, "installed": installed, "available": pin, "error": None}
        if not pin:
            held = self._newest.get(channel)
            if held and not refresh and time.monotonic() - held[1] < CHECK_SECONDS:
                status["available"] = held[0]
            else:
                try:
                    status["available"] = update_module.newest_release(channel)
                    self._newest[channel] = (status["available"], time.monotonic())
                except ConnectionError as error:
                    status["error"] = str(error)
        target = status["available"]
        if status["error"]:
            status["state"] = "unknown"
        elif not target:
            status["state"] = "none"
        elif not installed:
            status["state"] = "development"
        elif update_module.is_newer(target, installed):
            status["state"] = "available"
        elif update_module.is_newer(installed, target):
            status["state"] = "newer"
        else:
            status["state"] = "current"
        return status

    def set_channel(self, channel):
        if channel not in update_module.CHANNELS:
            raise WebError("The channel is 'stable' or 'prerelease'.")
        with self.c.exclusive():
            self.c._guard()
            try:
                file = ConfigFile(self.c.config_path)
                before = file.stamp
                file.set("update", "channel", channel)
                file.save()
            except ConfigChangedError as error:
                raise WebError(str(error), 409)
            except Exception as error:
                raise WebError(f"Could not save: {error}", 500)
        # nothing to reload: only 'goblin-speaks update' reads it. The stamps let an open editor carry on.
        return {"ok": True, "was": before, "stamp": fingerprint(self.c.config_path or config_module.CONFIG_PATH)}
