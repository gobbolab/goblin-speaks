"""Backup and restore: one zip with the config, the sounds, the plugins and the play log.

The zip carries a manifest with the app version, the config version and a SHA-256 for every file, so a
damaged or hand-edited backup is caught before anything is replaced. Restoring never writes outside the
machine's own folders, and always makes a safety backup first."""
import getpass
import hashlib
import json
import os
import shutil
import socket
import sqlite3
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath

from version import __version__

FORMAT = 1
KEEP_AUTOMATIC = 5
PARTS = ("config", "sounds", "plugins", "data")
AUTO_PREFIX = "auto-"
CONFIG_NAME = "config.yml"
DATA_FILES = ("plays.db",)


class BackupError(Exception):
    pass


@dataclass
class Locations:
    config: Path
    sounds: Path
    plugins: Path
    data: Path
    backups: Path

    @classmethod
    def current(cls):
        """Where this machine keeps things, as the config says (defaults if the config cannot be read)."""
        from config import CONFIG_PATH, Config
        from plays import data_dir
        sounds = Path("~/.goblin-speaks/sounds").expanduser()
        plugins = Path.home() / ".goblin-speaks" / "plugins"
        try:
            config = Config()
            sounds = Path(os.path.expanduser(str(config.get("audio_player.sounds_dir", str(sounds)))))
            plugins = Path(str(config.get("plugins.directory", str(plugins)))).expanduser()
        except Exception:
            pass
        backups = Path(os.environ.get("GOBLIN_BACKUP_DIR") or "/var/backups/goblin-speaks")
        return cls(CONFIG_PATH, sounds, plugins, data_dir(), backups)


def _sha(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _stamp():
    return datetime.now().strftime("%Y-%m-%d-%H%M%S")


def _config_version(path):
    try:
        from config_file import ConfigFile
        return ConfigFile(path).version
    except Exception:
        return None


def _files_of(folder):
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts)


def _copy_database(source, target):
    """A consistent copy of the play log, even while the machine is writing to it."""
    try:
        src = sqlite3.connect(f"{Path(source).resolve().as_uri()}?mode=ro", uri=True, timeout=5)
    except sqlite3.Error:
        src = sqlite3.connect(source, timeout=5)        # a database in WAL mode may not open read-only
    try:
        dst = sqlite3.connect(target)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()


def create_backup(loc, dest=None, sounds=True, parts=("config", "sounds", "plugins", "data"), name=None):
    """Write the zip and return its path. `dest` is a folder or a .zip path; the folder is made if missing."""
    dest = Path(dest).expanduser() if dest else Path.home() / "backups"
    if dest.suffix != ".zip":
        dest.mkdir(parents=True, exist_ok=True)
        dest = dest / (name or f"goblin-speaks-{socket.gethostname()}-{_stamp()}.zip")
        extra = 1
        while dest.exists():            # two in the same second must not overwrite each other
            extra += 1
            dest = dest.with_name(f"{dest.stem.rsplit('~', 1)[0]}~{extra}.zip")
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
    if not sounds:
        parts = tuple(p for p in parts if p != "sounds")

    entries = {}        # name in the zip -> file on disk
    with tempfile.TemporaryDirectory(prefix="goblin-backup-") as scratch:
        if "config" in parts and loc.config.is_file():
            entries[f"config/{CONFIG_NAME}"] = loc.config
        if "sounds" in parts:
            for path in _files_of(loc.sounds):
                entries[f"sounds/{path.relative_to(loc.sounds).as_posix()}"] = path
        if "plugins" in parts:
            for path in _files_of(loc.plugins):
                entries[f"plugins/{path.relative_to(loc.plugins).as_posix()}"] = path
        if "data" in parts:
            for filename in DATA_FILES:
                source = loc.data / filename
                if source.is_file():
                    copy = Path(scratch) / filename
                    try:
                        _copy_database(source, copy)
                    except sqlite3.Error as error:      # copying the bare file would lose what is still in the log
                        raise BackupError(f"The play log could not be copied: {error}")
                    entries[f"data/{filename}"] = copy
        if not entries:
            raise BackupError("There is nothing to back up: no config, sounds, plugins or play log were found.")

        manifest = {
            "format": FORMAT,
            "app_version": __version__,
            "config_version": _config_version(loc.config) if loc.config.is_file() else None,
            "created": datetime.now().astimezone().isoformat(timespec="seconds"),
            "host": socket.gethostname(),
            "parts": sorted({n.split("/")[0] for n in entries}),
            "files": {name: _sha(path) for name, path in entries.items()},
        }
        partial = dest.with_name(dest.name + ".part")
        try:
            fd = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "wb") as handle, zipfile.ZipFile(handle, "w", zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("manifest.json", json.dumps(manifest, indent=2))
                for name, path in entries.items():
                    # sounds are already compressed; squeezing them again only makes a Pi slow
                    stored = path.suffix.lower() in (".mp3", ".flac")
                    archive.write(path, name, compress_type=zipfile.ZIP_STORED if stored else None)
            os.replace(partial, dest)
        finally:
            if partial.exists():
                partial.unlink()
    return dest


def auto_settings():
    """(on, how many to keep, include the sounds) from the `backup` section of the config. Off unless asked for."""
    try:
        from config import Config
        config = Config()
        on = config.get("backup.automatic", False) is True
        keep = config.get("backup.keep", KEEP_AUTOMATIC)
        sounds = config.get("backup.sounds", True) is not False
    except Exception:
        return False, KEEP_AUTOMATIC, True
    keep = keep if isinstance(keep, int) and not isinstance(keep, bool) and keep >= 1 else KEEP_AUTOMATIC
    return on, keep, sounds


def auto_backup(loc, reason):
    """Before something that changes the machine, if backup.automatic is on: config, sounds (unless backup.sounds is
    false), plugins and play log. Returns the file, or None when it is off or could not be made. The sounds are left
    out, with a note, when the backup folder has no room for them. Never raises: a backup that cannot be made must
    not stop the update, but the caller is told."""
    on, keep, with_sounds = auto_settings()
    if not on:
        if reason == "restore":
            print("Automatic backups are off (backup.automatic), so the current state was not saved first.")
        return None
    try:
        loc.backups.mkdir(parents=True, exist_ok=True)
        parts = ("config", "sounds", "plugins", "data") if with_sounds else ("config", "plugins", "data")
        need = sum(p.stat().st_size for p in _files_of(loc.sounds)) if with_sounds else 0
        if need and shutil.disk_usage(loc.backups).free < need * 1.2 + (50 << 20):
            parts = ("config", "plugins", "data")
            print(f"Not enough free space in {loc.backups} for the sounds ({need / 1e6:.0f} MB); "
                  "this automatic backup leaves them out.", file=sys.stderr)
        path = create_backup(loc, loc.backups, parts=parts, name=f"{AUTO_PREFIX}{reason}-{_stamp()}.zip")
        old = sorted(loc.backups.glob(f"{AUTO_PREFIX}*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
        for stale in old[keep:]:
            stale.unlink(missing_ok=True)
        return path
    except (OSError, BackupError, sqlite3.Error) as error:
        print(f"Could not make the automatic backup first: {error}", file=sys.stderr)
        return None


# ------------------------------------------------------------------------------------------ reading

@dataclass
class Backup:
    path: Path
    manifest: dict

    @property
    def names(self):
        return sorted(self.manifest["files"])

    def part(self, part):
        return [n for n in self.names if n.split("/")[0] == part]


def _safe_name(name):
    pure = PurePosixPath(name)
    if pure.is_absolute() or ".." in pure.parts or "\\" in name or name.startswith("/") or not pure.parts \
            or pure.parts[0] not in PARTS:
        raise BackupError(f"The backup holds an unsafe path ({name!r}). It was not restored.")
    return pure


def open_backup(path):
    """Read and verify a backup. Raises BackupError for anything wrong with it."""
    path = Path(path).expanduser()
    if not path.is_file():
        raise BackupError(f"No such backup: {path}")
    try:
        with zipfile.ZipFile(path) as archive:
            if "manifest.json" not in archive.namelist():
                raise BackupError("This is not a Goblin Speaks backup (no manifest.json).")
            manifest = json.loads(archive.read("manifest.json"))
            if manifest.get("format") != FORMAT or not isinstance(manifest.get("files"), dict):
                raise BackupError("This backup is from an unknown format and cannot be read by this version.")
            members = set(archive.namelist()) - {"manifest.json"}
            if members != set(manifest["files"]):
                raise BackupError("The backup does not match its manifest: files were added or are missing.")
            for name, expected in manifest["files"].items():
                _safe_name(name)
                digest = hashlib.sha256()
                with archive.open(name) as handle:
                    for chunk in iter(lambda: handle.read(1 << 20), b""):
                        digest.update(chunk)
                if digest.hexdigest() != expected:
                    raise BackupError(f"'{name}' is damaged: its checksum does not match. Nothing was restored.")
    except (zipfile.BadZipFile, json.JSONDecodeError, OSError) as error:
        raise BackupError(f"The backup cannot be read: {error}")
    return Backup(path, manifest)


def describe(backup, loc, only=None):
    """What restoring would do, per part: [(part, files in backup, files on the machine now)]."""
    rows = []
    for part in PARTS:
        if only and part not in only:
            continue
        names = backup.part(part)
        if not names:
            continue
        now = {"config": [loc.config] if loc.config.is_file() else [],
               "sounds": _files_of(loc.sounds), "plugins": _files_of(loc.plugins),
               "data": [loc.data / f for f in DATA_FILES if (loc.data / f).is_file()]}[part]
        rows.append((part, len(names), len(now)))
    return rows


# ------------------------------------------------------------------------------------------ restoring

def _chown_to_goblin(path):
    if os.geteuid() != 0:
        return
    try:
        import pwd
        user = pwd.getpwnam("goblin")
    except (ImportError, KeyError):
        return
    for item in [path, *(path.rglob("*") if path.is_dir() else [])]:
        os.chown(item, user.pw_uid, user.pw_gid)


def _swap(staged, target):
    """Put `staged` (a folder next to `target`, on the same disk) where `target` is. The old one is renamed
    away first and removed once the new is in place; if the rename fails the old one is put back."""
    old = None
    if target.exists():
        old = target.with_name(f".{target.name}.old-{os.getpid()}")
        shutil.rmtree(old, ignore_errors=True)
        os.rename(target, old)
    try:
        os.rename(staged, target)
    except OSError:
        if old is not None:
            os.rename(old, target)
        raise
    if old is not None:
        shutil.rmtree(old, ignore_errors=True)


def _extract_tree(archive, names, strip, scratch):
    root = Path(scratch)
    for name in names:
        relative = PurePosixPath(name).relative_to(strip)
        out = root / relative
        out.parent.mkdir(parents=True, exist_ok=True)
        with archive.open(name) as source, open(out, "wb") as target:
            shutil.copyfileobj(source, target)
        moment = datetime(*archive.getinfo(name).date_time).timestamp()
        os.utime(out, (moment, moment))
    return root


def _fix_mouth_files(sounds):
    """A mouth track older than its sound is thrown away as stale (zip times are only exact to 2 seconds),
    so make each track at least as new as the sound it belongs to."""
    for track in Path(sounds).rglob("*.json"):
        stem = track.name[: -len(".mouth.json")] if track.name.endswith(".mouth.json") else track.stem
        newest = max((p.stat().st_mtime for p in track.parent.iterdir()
                      if p.is_file() and p != track and p.name.startswith(stem + ".")
                      and not p.name.endswith((".json", ".bak", ".tmp"))), default=0)
        if newest > track.stat().st_mtime:
            os.utime(track, (newest, newest))


def restore(backup, loc, only=None):
    """Replace the machine's files with the backup's. Returns a list of lines saying what was done.
    The caller has stopped the machine, confirmed, and made the safety backup."""
    from config import CONFIG_VERSION
    version = backup.manifest.get("config_version")
    if isinstance(version, int) and version > CONFIG_VERSION:
        raise BackupError(f"The backup's config is version {version}, newer than this release understands "
                          f"({CONFIG_VERSION}). Update Goblin Speaks first, then restore.")
    notes = []
    targets = {"sounds": loc.sounds, "plugins": loc.plugins}
    side = []           # staging folders next to their targets; whatever is left is removed at the end
    try:
        with zipfile.ZipFile(backup.path) as archive, tempfile.TemporaryDirectory(prefix="goblin-restore-") as scratch:
            wanted = [p for p in PARTS if (not only or p in only) and backup.part(p)]
            staged = {}
            for part in wanted:         # everything is unpacked, and checked, before anything is replaced
                if part in targets:     # beside the target, so that replacing it is a rename
                    target = targets[part]
                    target.parent.mkdir(parents=True, exist_ok=True)
                    folder = target.with_name(f".{target.name}.new-{os.getpid()}")
                    shutil.rmtree(folder, ignore_errors=True)
                    side.append(folder)
                else:
                    folder = Path(scratch) / part
                _extract_tree(archive, backup.part(part), PurePosixPath(part), folder)
                staged[part] = folder
            if "config" in staged:
                problems = _config_problems(staged["config"] / CONFIG_NAME)
                if problems:
                    raise BackupError("The config in the backup does not pass the check, so it was not restored:"
                                      "\n  " + "\n  ".join(problems))
            for part, folder in staged.items():
                if part == "config":
                    shutil.copyfile(folder / CONFIG_NAME, loc.config.with_name(loc.config.name + ".restoring"))
                    os.replace(loc.config.with_name(loc.config.name + ".restoring"), loc.config)
                    _chown_to_goblin(loc.config)
                elif part == "data":
                    loc.data.mkdir(parents=True, exist_ok=True)
                    for filename in DATA_FILES:
                        if (folder / filename).is_file():
                            for extra in ("-wal", "-shm"):
                                (loc.data / (filename + extra)).unlink(missing_ok=True)
                            shutil.copyfile(folder / filename, loc.data / (filename + ".restoring"))
                            os.replace(loc.data / (filename + ".restoring"), loc.data / filename)
                            _chown_to_goblin(loc.data / filename)
                else:
                    if part == "sounds":
                        _fix_mouth_files(folder)
                    _chown_to_goblin(folder)
                    _swap(folder, targets[part])
                notes.append(f"Restored {part}.")
    finally:
        for folder in side:
            shutil.rmtree(folder, ignore_errors=True)
    return notes


def _config_problems(path):
    from config_check import check_file, errors_in
    try:
        return [str(f) for f in errors_in(check_file(path))]
    except Exception as error:
        return [f"could not be checked: {error}"]


def list_backups(loc):
    """The automatic backups, newest first."""
    if not loc.backups.is_dir():
        return []
    return sorted(loc.backups.glob("*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
