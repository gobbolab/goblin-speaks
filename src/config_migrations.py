"""Moves a config file from one format version to the next.

Each step takes the ConfigFile (so comments survive) and returns a list of lines saying what it changed.
A release that renames, moves or removes a setting adds a step here and raises config.CONFIG_VERSION by one."""
from config import CONFIG_VERSION


def _from_0(file):
    """Version 0 is any file from before config_version existed. Its format is version 1's, so only the
    number is added."""
    return []


MIGRATIONS = {0: _from_0}       # version it starts from -> step to the next version


def migrate(file):
    """Bring `file` (a ConfigFile) up to CONFIG_VERSION. Returns what changed; saving is the caller's job."""
    notes = []
    version = file.version
    while version < CONFIG_VERSION:
        notes += MIGRATIONS[version](file)
        version += 1
    file.set_version(CONFIG_VERSION)
    return notes
