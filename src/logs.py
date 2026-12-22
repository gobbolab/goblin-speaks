"""The machine's log file: what the launcher and the application printed, kept after the tmux session is gone."""
import os
import time
from pathlib import Path

DEFAULT_LOG = "/var/log/goblin-speaks/goblin.log"


def log_path():
    return Path(os.environ.get("GOBLIN_LOG_FILE") or DEFAULT_LOG)


def last_lines(path, count):
    """The last `count` lines, reaching into the previous (rotated) file when the current one is short."""
    lines = []
    for candidate in (path, path.with_name(path.name + ".1")):
        if len(lines) >= count or not candidate.is_file():
            continue
        try:
            with open(candidate, "r", errors="replace") as handle:
                lines = handle.read().splitlines() + lines
        except OSError:
            continue
    return lines[-count:] if count > 0 else lines


def follow(path, emit, stop=lambda: False, interval=0.5):
    """Call emit(line) for each line added to the log from now on, until stop() says so. Survives the file being
    rotated or emptied (a new file is read from its start)."""
    handle, inode, first = None, None, True
    try:
        while not stop():
            try:
                status = os.stat(path)
            except OSError:
                time.sleep(interval)
                continue
            if handle is None or status.st_ino != inode or status.st_size < handle.tell():
                if handle:
                    handle.close()
                handle, inode = open(path, "r", errors="replace"), status.st_ino
                if first:
                    handle.seek(0, os.SEEK_END)
                first = False
            line = handle.readline()
            if line:
                emit(line.rstrip("\n"))
            else:
                time.sleep(interval)
    finally:
        if handle:
            handle.close()
