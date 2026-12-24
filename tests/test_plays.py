import sqlite3

import pytest

from plays import PlayLog, format_stats, parse_since


@pytest.fixture
def log(tmp_path):
    result = PlayLog(tmp_path / "plays.db")
    yield result
    result.close()


def test_start_and_finish_are_counted(log):
    play = log.start("fortune", "button")
    assert log.count() == 1
    log.finish(play, "finished")
    stats = log.stats()
    assert stats["total"] == 1 and stats["today"] == 1
    assert stats["per_sequence"] == [("fortune", 1)]
    assert stats["last_play"]["sequence"] == "fortune"


def test_ignored_triggers_are_not_plays(log):
    log.ignored("fortune", "button")
    assert log.count() == 0
    assert log.stats()["by_status"] == {"ignored": 1}
    assert "ignored" in log.csv()


def test_unfinished_play_becomes_interrupted_on_reopen(tmp_path):
    first = PlayLog(tmp_path / "p.db")
    first.start("fortune", "button")
    first.close()
    second = PlayLog(tmp_path / "p.db")
    assert second.stats()["by_status"] == {"interrupted": 1}
    assert second.count() == 1
    second.close()


def test_refill_mark_counts_from_then(log):
    log.finish(log.start("a", "menu"), "finished")
    log.mark("refill")
    assert log.stats()["since_refill"] == 0
    log.finish(log.start("a", "menu"), "finished")
    log.finish(log.start("b", "menu"), "finished")
    stats = log.stats()
    assert stats["since_refill"] == 2 and stats["total"] == 3
    assert "Since refill:     2" in format_stats(stats)


def test_unwritable_location_never_raises(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    log = PlayLog(blocker / "plays.db")     # a folder cannot be made below a file
    assert not log.enabled
    assert log.start("a", "menu") is None
    log.finish(None, "finished")
    log.ignored("a", "menu")
    assert log.count() == 0
    assert "not available" in format_stats(log.stats())


def test_write_failure_after_open_is_quiet(log, capsys):
    log._db.close()
    assert log.start("a", "menu") is None
    assert capsys.readouterr().err.count("Play log is off") == 1
    log.start("a", "menu")
    assert capsys.readouterr().err == ""


def test_parse_since():
    assert parse_since("2026-12-01").startswith("2026-1")
    assert parse_since("7d") < parse_since("1d")
    with pytest.raises(ValueError):
        parse_since("last week")


def test_csv_has_header_and_rows(log):
    log.finish(log.start("a", "menu"), "finished")
    lines = log.csv().splitlines()
    assert lines[0].startswith("id,started_at_utc")
    assert len(lines) == 2 and lines[1].count(",") == 6


def test_player_records_plays(tmp_path):
    from sequence import SequencePlayer

    class Part:
        def go(self):
            return None

        def boom(self):
            raise RuntimeError("x")

    log = PlayLog(tmp_path / "p.db")
    player = SequencePlayer({"p": Part()}, plays=log)
    player._sequences = {"ok": {"blocks": [{"component": "p", "action": "go"}]},
                        "bad": {"blocks": [{"component": "p", "action": "boom"}]}}
    player.play("ok", "menu")
    with pytest.raises(RuntimeError):
        player.play("bad", "button")
    stats = log.stats()
    assert stats["by_status"] == {"finished": 1, "error": 1}
    assert "plays today 2" in player.status()
    log.close()


def test_a_second_opener_does_not_mark_a_running_play_interrupted(tmp_path):
    machine = PlayLog(tmp_path / "p.db")
    machine.start("fortune", "button")
    viewer = PlayLog(tmp_path / "p.db", recover=False)
    assert viewer.stats()["by_status"] == {"started": 1}
    viewer.close()
    machine.close()
