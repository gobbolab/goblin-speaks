"""The play log: one row per sequence play, kept in a small SQLite file in the data folder.

It exists to answer "how many plays since I last refilled the cards?", so it is built to survive power cuts
(each row is written to disk before the call returns) and never to get in the way: if the file cannot be
written, the machine keeps playing and the problem is printed once."""
import csv
import io
import os
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEFAULT_DATA_DIR = "/var/lib/goblin-speaks"
STATUSES = ("started", "finished", "error", "stopped", "ignored", "interrupted")
REFILL = "refill"       # the mark `stats --mark refill` leaves; the counts "since refill" start there

_SCHEMA = """
CREATE TABLE IF NOT EXISTS plays (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,       -- UTC, ISO 8601
    ended_at TEXT,
    sequence TEXT NOT NULL,
    source TEXT NOT NULL,           -- the activator's name, or 'menu' / 'web'
    status TEXT NOT NULL,
    clock_ok INTEGER                -- 1 if the clock was synchronised, 0 if not, NULL if unknown
);
CREATE TABLE IF NOT EXISTS marks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    label TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS plays_started ON plays (started_at);
"""


def data_dir():
    return Path(os.environ.get("GOBLIN_DATA_DIR") or DEFAULT_DATA_DIR)


def default_path():
    return data_dir() / "plays.db"


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _parse(text):
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)


def _give_to_goblin(db_path):
    """A log first opened by root (sudo goblin-speaks stats) must still be writable by the service."""
    if not hasattr(os, "geteuid") or os.geteuid() != 0:
        return
    try:
        import pwd
        user = pwd.getpwnam("goblin")
        for suffix in ("", "-wal", "-shm"):
            path = Path(str(db_path) + suffix)
            if path.exists():
                os.chown(path, user.pw_uid, user.pw_gid)
    except (ImportError, KeyError, OSError):
        pass


class _Clock:
    """Is the system clock synchronised? Asked of systemd and remembered for a minute."""
    def __init__(self):
        self._at = 0.0
        self._value = None

    def ok(self):
        if time.monotonic() - self._at < 60 and self._at:
            return self._value
        self._at = time.monotonic()
        try:
            out = subprocess.run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"],
                                 capture_output=True, text=True, timeout=3).stdout.strip()
            self._value = 1 if out == "yes" else 0 if out == "no" else None
        except (OSError, subprocess.SubprocessError):
            self._value = None
        return self._value


class PlayLog:
    def __init__(self, path=None, recover=True):
        """recover: mark plays still 'started' from an earlier run as interrupted. Only the machine's own run
        should (a `stats` command opened beside it must not)."""
        self.recover = recover
        self.path = Path(path) if path else default_path()
        self._lock = threading.Lock()
        self._clock = _Clock()
        self._db = None
        self._warned = False
        self._open()

    # -- opening and failing quietly -------------------------------------------------------------------
    def _open(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None, timeout=5)
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            db.executescript(_SCHEMA)
            # a play still "started" from an earlier run never ended: the program or the power stopped it
            if self.recover:
                db.execute("UPDATE plays SET status='interrupted' WHERE status='started'")
            self._db = db
            _give_to_goblin(self.path)
        except (sqlite3.Error, OSError) as error:
            self._db = None
            self._warn(f"cannot open {self.path} ({error})")

    def _warn(self, text):
        if not self._warned:
            self._warned = True
            print(f"Play log is off: {text}. Plays are not being counted.", file=sys.stderr)

    @property
    def enabled(self):
        return self._db is not None

    def _execute(self, sql, args=(), fetch=False):
        """Run one statement; None if the log is off or the write failed. With fetch, the rows (the connection
        is shared between threads, so they are read while the lock is held)."""
        if self._db is None:
            return None
        with self._lock:
            try:
                cursor = self._db.execute(sql, args)
                return cursor.fetchall() if fetch else cursor
            except sqlite3.Error as error:
                self._warn(str(error))
                return None

    def close(self):
        with self._lock:
            if self._db is not None:
                try:
                    self._db.close()
                except sqlite3.Error:
                    pass
                self._db = None

    # -- writing ---------------------------------------------------------------------------------------
    def start(self, sequence, source):
        cursor = self._execute("INSERT INTO plays (started_at, sequence, source, status, clock_ok) "
                               "VALUES (?, ?, ?, 'started', ?)", (_now(), sequence, source, self._clock.ok()))
        return cursor.lastrowid if cursor is not None else None

    def finish(self, play_id, status):
        if play_id is not None:
            self._execute("UPDATE plays SET status=?, ended_at=? WHERE id=?", (status, _now(), play_id))

    def ignored(self, sequence, source):
        """A trigger that arrived while another sequence was playing: recorded, but not a play."""
        now = _now()
        self._execute("INSERT INTO plays (started_at, ended_at, sequence, source, status, clock_ok) "
                      "VALUES (?, ?, ?, ?, 'ignored', ?)", (now, now, sequence, source, self._clock.ok()))

    def mark(self, label):
        self._execute("INSERT INTO marks (at, label) VALUES (?, ?)", (_now(), label))

    # -- reading ---------------------------------------------------------------------------------------
    def _rows(self, sql, args=()):
        rows = self._execute(sql, args, fetch=True)
        return rows if rows is not None else []

    def last_mark(self, label=REFILL):
        rows = self._rows("SELECT at FROM marks WHERE label=? ORDER BY id DESC LIMIT 1", (label,))
        return rows[0][0] if rows else None

    def count(self, since=None, until=None):
        """Plays that ran (finished, stopped early, failed or interrupted), not the ignored triggers."""
        sql, args = "SELECT COUNT(*) FROM plays WHERE status NOT IN ('ignored')", []
        if since:
            sql += " AND started_at >= ?"
            args.append(since)
        if until:
            sql += " AND started_at < ?"
            args.append(until)
        return self._rows(sql, args)[0][0] if self.enabled else 0

    def last_play(self):
        rows = self._rows("SELECT started_at, sequence FROM plays WHERE status!='ignored' ORDER BY id DESC LIMIT 1")
        return rows[0] if rows else None

    def stats(self, since=None):
        """A summary for the `stats` command, the menu and the web page. Times in `since` are UTC ISO strings."""
        now = datetime.now(timezone.utc)
        local_midnight = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
        fmt = lambda moment: moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        refill = self.last_mark()
        per_sequence = self._rows(
            "SELECT sequence, COUNT(*) FROM plays WHERE status!='ignored' AND started_at >= ? "
            "GROUP BY sequence ORDER BY COUNT(*) DESC, sequence", (since or "",))
        by_status = dict(self._rows("SELECT status, COUNT(*) FROM plays WHERE started_at >= ? GROUP BY status",
                                    (since or "",)))
        last = self.last_play()
        return {
            "enabled": self.enabled,
            "path": str(self.path),
            "today": self.count(since=fmt(local_midnight)),
            "last_7_days": self.count(since=fmt(now - timedelta(days=7))),
            "total": self.count(),
            "since": since,
            "in_range": self.count(since=since) if since else self.count(),
            "per_sequence": per_sequence,
            "by_status": by_status,
            "last_play": {"at": last[0], "sequence": last[1]} if last else None,
            "refill_at": refill,
            "since_refill": self.count(since=refill) if refill else None,
            "clock_unsynced": bool(self._rows("SELECT 1 FROM plays WHERE clock_ok=0 LIMIT 1")),
        }

    def csv(self, since=None):
        rows = self._rows("SELECT id, started_at, ended_at, sequence, source, status, clock_ok FROM plays "
                          "WHERE started_at >= ? ORDER BY id", (since or "",))
        out = io.StringIO()
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["id", "started_at_utc", "ended_at_utc", "sequence", "source", "status", "clock_ok"])
        writer.writerows(rows)
        return out.getvalue()

    def status_text(self):
        """One short line for the menu: plays today, total, and when the last one was."""
        if not self.enabled:
            return "play log off"
        stats = self.stats()
        text = f"plays today {stats['today']}  total {stats['total']}"
        if stats["since_refill"] is not None:
            text += f"  since refill {stats['since_refill']}"
        if stats["last_play"]:
            text += f"  last {local_time(stats['last_play']['at'])}"
        return text


def local_time(utc_text, fmt="%H:%M"):
    try:
        return _parse(utc_text).astimezone().strftime(fmt)
    except ValueError:
        return utc_text


def parse_since(text):
    """`--since` takes a date (2026-12-01), a date and time, or a number of days ('7d'); local time. Returns UTC ISO."""
    text = text.strip()
    if text.endswith("d") and text[:-1].isdigit():
        moment = datetime.now(timezone.utc) - timedelta(days=int(text[:-1]))
    else:
        try:
            moment = datetime.fromisoformat(text)
        except ValueError:
            raise ValueError(f"cannot read '{text}' as a date: use 2026-12-01, '2026-12-01 14:30' or 7d")
        if moment.tzinfo is None:
            moment = moment.astimezone()        # local time
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def format_stats(stats):
    if not stats["enabled"]:
        return f"The play log is not available ({stats['path']})."
    lines = [f"Plays today:      {stats['today']}",
             f"Last 7 days:      {stats['last_7_days']}",
             f"Total:            {stats['total']}"]
    if stats["last_play"]:
        lines.append(f"Last play:        {local_time(stats['last_play']['at'], '%Y-%m-%d %H:%M')}"
                     f"  ({stats['last_play']['sequence']})")
    else:
        lines.append("Last play:        never")
    if stats["refill_at"]:
        lines.append(f"Since refill:     {stats['since_refill']}  "
                     f"(marked {local_time(stats['refill_at'], '%Y-%m-%d %H:%M')})")
    else:
        lines.append("Since refill:     no refill marked yet. Mark one with: goblin-speaks stats --mark refill")
    if stats["since"]:
        lines.append(f"Since {local_time(stats['since'], '%Y-%m-%d %H:%M')}:  {stats['in_range']}")
    if stats["per_sequence"]:
        lines.append("")
        lines.append("By sequence" + (" (in range):" if stats["since"] else ":"))
        width = max(len(name) for name, _ in stats["per_sequence"])
        lines += [f"  {name.ljust(width)}  {count}" for name, count in stats["per_sequence"]]
    odd = {k: v for k, v in stats["by_status"].items() if k in ("error", "stopped", "interrupted", "ignored")}
    if odd:
        lines.append("")
        lines.append("Not finished normally: " + ", ".join(f"{count} {name}" for name, count in odd.items()))
    if stats["clock_unsynced"]:
        lines.append("")
        lines.append("Some plays were logged while the clock was not synchronised, so their times may be off.")
    return "\n".join(lines)
