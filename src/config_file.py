"""Reads and writes one component's settings in config.yml, for the test screen's editor.

The file is read and written with ruamel.yaml's round-trip mode, so its comments and layout survive a save."""
import contextlib
import hashlib
import io
import os
import shutil
from pathlib import Path

import yaml
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap

import config as config_module
from config import CONFIG_VERSION


class ConfigWriteError(Exception):
    pass


class ConfigChangedError(ConfigWriteError):
    """The file is not what the editor read, so the save was refused."""


def check_type(default, value):
    """Return an error message if value cannot stand in for a setting whose default is `default`."""
    if default is None:
        return None
    if isinstance(default, bool):
        ok = isinstance(value, bool)
    elif isinstance(default, (int, float)):
        ok = isinstance(value, (int, float)) and not isinstance(value, bool)
    elif isinstance(default, (list, tuple)):
        ok = isinstance(value, list)
    elif isinstance(default, str):
        ok = isinstance(value, str)
    else:
        ok = True
    if ok:
        return None
    kind = {bool: "true or false", int: "a number", float: "a number", list: "a list like [1, 2]",
            tuple: "a list like [1, 2]", str: "text"}.get(type(default), type(default).__name__)
    return f"expected {kind}"


def parse_value(text):
    """Text typed by the user to a value, using YAML rules: 5, 0.5, true, [1, 2], hello."""
    return yaml.safe_load(text)


def _round_trip():
    yaml_rt = YAML(typ='rt')
    yaml_rt.indent(mapping=2, sequence=4, offset=2)        # the layout the sample config uses
    yaml_rt.width = 100
    yaml_rt.default_flow_style = None       # short lists the editor adds stay on one line, like [17, 18]
    return yaml_rt


def plain(value):
    """The same value as ordinary dicts, lists and numbers, which is what the rest of the program expects."""
    if isinstance(value, dict):
        return {str(key): plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(item) for item in value]
    if isinstance(value, bool):
        return bool(value)
    if isinstance(value, int):
        return int(value)
    if isinstance(value, float):
        return float(value)
    if isinstance(value, str):
        return str(value)
    return value


def show_value(value):
    if isinstance(value, str):
        return value
    text = yaml.safe_dump(value, default_flow_style=True, width=10_000).strip()
    return text[:-4].strip() if text.endswith("\n...") else text


def _write_text(path, text):
    """Write to a temporary file and rename it over the config, so that losing power mid-write cannot leave
    a half-written file. When the folder does not let us create files, write the file in place instead."""
    temp = path.with_name(path.name + ".tmp")
    try:
        with open(temp, 'w') as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        if path.exists():
            shutil.copymode(path, temp)
            try:
                status = path.stat()
                os.chown(temp, status.st_uid, status.st_gid)    # the file keeps its owner
            except OSError:
                pass
        os.replace(temp, path)
    except PermissionError:
        if temp.exists():
            temp.unlink()
        with open(path, 'w') as handle:
            handle.write(text)


def fingerprint(path):
    """A short stamp of what the file holds now (None if there is no file), to notice that someone else changed
    it between reading and saving."""
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]
    except OSError:
        return None


@contextlib.contextmanager
def _locked(path):
    """One writer at a time, across the menu, the web page and the command line. If the lock file cannot be
    made (a folder the account may not write to) the check on the fingerprint still protects the save."""
    handle = None
    try:
        import fcntl
        handle = open(path.with_name(path.name + ".lock"), "a")
        fcntl.flock(handle, fcntl.LOCK_EX)
    except (ImportError, OSError):
        if handle is not None:
            handle.close()
        handle = None
    try:
        yield
    finally:
        if handle is not None:
            handle.close()         # closing releases the lock


def _check_unchanged(path, expected):
    if expected is not None and fingerprint(path) != expected:
        raise ConfigChangedError(f"{path} was changed by someone else (the menu, the web page or an editor) after "
                               "it was read, so nothing was saved. Open it again and redo the change.")


def save_text(path, text, expected=None):
    """Replace the config with exactly this text, keeping the previous file as config.yml.bak. Returns the
    backup's path (None if there was no file or it could not be copied). Raises ConfigWriteError.
    `expected` is the fingerprint of the file as the editor read it; a different file is not overwritten."""
    path = Path(path)
    with _locked(path):
        _check_unchanged(path, expected)
        return _save_text(path, text)


def _save_text(path, text):
    backup = path.with_name(path.name + ".bak")
    try:
        if path.exists():
            try:
                shutil.copy2(path, backup)
            except OSError:
                backup = None
        else:
            backup = None
        _write_text(path, text)
    except PermissionError:
        raise ConfigWriteError(f"No permission to write {path}. Run once: sudo chown goblin {path.parent} {path}")
    except OSError as error:
        raise ConfigWriteError(f"Could not write {path}: {error}")
    return backup


class ConfigFile:
    def __init__(self, path=None):
        self.path = path or config_module.CONFIG_PATH
        self.data = CommentedMap()
        if self.path.exists():
            with open(self.path) as handle:
                self.data = _round_trip().load(handle) or CommentedMap()
        if not isinstance(self.data, dict):
            raise ConfigWriteError(f"{self.path} must hold settings as name: value lines, "
                                   f"not {type(self.data).__name__}. Fix the file by hand.")
        self.dirty = False
        self.stamp = fingerprint(self.path)     # what was read; a save refuses to overwrite a different file
        self._new = not self.data           # nothing there yet: the first save starts at the current version

    def _section(self, prefix, create=False):
        node = self.data
        for part in prefix.split('.'):
            if not isinstance(node.get(part), dict):
                if not create:
                    return {}
                node[part] = CommentedMap()     # also replaces a blank section, which YAML reads as null
            node = node[part]
        return node

    def values(self, prefix):
        return plain(self._section(prefix))

    def set(self, prefix, key, value):
        self._section(prefix, create=True)[key] = value
        self.dirty = True

    def unset(self, prefix, key):
        section = self._section(prefix)
        if key in section:
            del section[key]
            self.dirty = True

    @property
    def version(self):
        """The file's config_version; 0 for a file from before there was one."""
        return self.data.get('config_version', 0)

    def set_version(self, number):
        if 'config_version' in self.data:
            self.data['config_version'] = number
        elif isinstance(self.data, CommentedMap):
            self.data.insert(0, 'config_version', number)       # the first line of the file
        else:
            self.data['config_version'] = number
        self.dirty = True

    def _write(self):
        buffer = io.StringIO()
        _round_trip().dump(self.data, buffer)
        _write_text(self.path, buffer.getvalue())

    def save(self):
        """Write the file, keeping the previous copy as config.yml.bak. Comments and layout are kept."""
        if self._new and 'config_version' not in self.data:
            self.set_version(CONFIG_VERSION)
        backup = self.path.with_name(self.path.name + ".bak")
        try:
            with _locked(self.path):
                _check_unchanged(self.path, self.stamp)
                if self.path.exists():
                    try:
                        shutil.copy2(self.path, backup)
                    except OSError:
                        backup = None
                self._write()
        except PermissionError:
            raise ConfigWriteError(
                f"No permission to write {self.path}. Run once: sudo chown goblin {self.path.parent} {self.path}  "
                "(updating the package does this too), or open the menu with sudo to edit.")
        except OSError as error:
            raise ConfigWriteError(f"Could not write {self.path}: {error}")
        self.dirty = False
        self.stamp = fingerprint(self.path)
        return backup
