"""Reads and writes one component's settings in config.yml, for the test screen's editor."""
import copy
import os
import shutil

import yaml

import config as config_module


class ConfigWriteError(Exception):
    pass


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


def show_value(value):
    if isinstance(value, str):
        return value
    text = yaml.safe_dump(value, default_flow_style=True, width=10_000).strip()
    return text[:-4].strip() if text.endswith("\n...") else text


class ConfigFile:
    def __init__(self, path=None):
        self.path = path or config_module.CONFIG_PATH
        self.data = {}
        if self.path.exists():
            with open(self.path) as handle:
                self.data = yaml.safe_load(handle) or {}
        if not isinstance(self.data, dict):
            raise ConfigWriteError(f"{self.path} must hold settings as name: value lines, "
                                   f"not {type(self.data).__name__}. Fix the file by hand.")
        self.dirty = False

    def _section(self, prefix, create=False):
        node = self.data
        for part in prefix.split('.'):
            if not isinstance(node.get(part), dict):
                if not create:
                    return {}
                node[part] = {}         # also replaces a blank section, which YAML reads as null
            node = node[part]
        return node

    def values(self, prefix):
        return copy.deepcopy(self._section(prefix))

    def set(self, prefix, key, value):
        self._section(prefix, create=True)[key] = value
        self.dirty = True

    def unset(self, prefix, key):
        section = self._section(prefix)
        if key in section:
            del section[key]
            self.dirty = True

    def _write(self):
        """Write to a temporary file and rename it over the config, so that losing power mid-write cannot leave
        a half-written file. When the folder does not let us create files, write the file in place instead."""
        text = yaml.safe_dump(self.data, sort_keys=False, default_flow_style=None, width=100)
        temp = self.path.with_name(self.path.name + ".tmp")
        try:
            with open(temp, 'w') as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            if self.path.exists():
                shutil.copymode(self.path, temp)
                try:
                    status = self.path.stat()
                    os.chown(temp, status.st_uid, status.st_gid)    # the file keeps its owner
                except OSError:
                    pass
            os.replace(temp, self.path)
        except PermissionError:
            if temp.exists():
                temp.unlink()
            with open(self.path, 'w') as handle:
                handle.write(text)

    def save(self):
        """Write the file, keeping the previous copy as config.yml.bak. Comments are not kept."""
        backup = self.path.with_name(self.path.name + ".bak")
        try:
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
        return backup
