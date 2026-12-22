import json
import os
import zipfile

import pytest

from backup import (BackupError, Locations, auto_backup, create_backup, describe, list_backups, open_backup,
                    restore)
from plays import PlayLog

GOOD_CONFIG = "config_version: 2\nsequences: {}\n"


@pytest.fixture
def loc(tmp_path):
    home = tmp_path / "machine"
    (home / "sounds" / "greetings").mkdir(parents=True)
    (home / "sounds" / "greetings" / "hello.wav").write_bytes(b"RIFFxxxx")
    (home / "sounds" / "greetings" / "hello.mouth.json").write_text("[0.1, 0.5]")
    (home / "plugins" / "dispenser").mkdir(parents=True)
    (home / "plugins" / "dispenser" / "mine.py").write_text("x = 1\n")
    (home / "data").mkdir()
    log = PlayLog(home / "data" / "plays.db")
    log.finish(log.start("fortune", "button"), "finished")
    log.close()
    (home / "config.yml").write_text(GOOD_CONFIG)
    return Locations(config=home / "config.yml", sounds=home / "sounds", plugins=home / "plugins",
                     data=home / "data", backups=tmp_path / "backups")


@pytest.fixture(autouse=True)
def no_config_check(monkeypatch):
    # the restored config is checked with the real checker, which needs the hardware libraries for components
    monkeypatch.setattr("backup._config_problems", lambda path: [])


@pytest.fixture(autouse=True)
def automatic_on(monkeypatch):
    monkeypatch.setattr("backup.auto_settings", lambda: (True, 5, True))


def test_round_trip(loc, tmp_path):
    path = create_backup(loc, tmp_path / "out")
    assert path.suffix == ".zip" and oct(path.stat().st_mode & 0o777) == "0o600"
    backup = open_backup(path)
    assert set(backup.manifest["parts"]) == {"config", "sounds", "plugins", "data"}

    loc.config.write_text("config_version: 2\nsequences: {changed: []}\n")
    (loc.sounds / "greetings" / "hello.wav").write_bytes(b"other")
    (loc.sounds / "extra.wav").write_bytes(b"gone after restore")
    restore(backup, loc)
    assert loc.config.read_text() == GOOD_CONFIG
    assert (loc.sounds / "greetings" / "hello.wav").read_bytes() == b"RIFFxxxx"
    assert not (loc.sounds / "extra.wav").exists()
    assert (loc.plugins / "dispenser" / "mine.py").read_text() == "x = 1\n"
    log = PlayLog(loc.data / "plays.db")
    assert log.count() == 1
    log.close()
    mouth, sound = loc.sounds / "greetings" / "hello.mouth.json", loc.sounds / "greetings" / "hello.wav"
    assert mouth.stat().st_mtime >= sound.stat().st_mtime


def test_no_sounds_leaves_them_out(loc, tmp_path):
    backup = open_backup(create_backup(loc, tmp_path / "o", sounds=False))
    assert "sounds" not in backup.manifest["parts"]


def test_only_restores_one_part(loc, tmp_path):
    backup = open_backup(create_backup(loc, tmp_path / "o"))
    loc.config.write_text("config_version: 2\nchanged: true\n")
    (loc.plugins / "dispenser" / "mine.py").write_text("x = 2\n")
    restore(backup, loc, only={"config"})
    assert loc.config.read_text() == GOOD_CONFIG
    assert (loc.plugins / "dispenser" / "mine.py").read_text() == "x = 2\n"


def test_damaged_file_is_caught(loc, tmp_path):
    path = create_backup(loc, tmp_path / "o")
    tampered = tmp_path / "t.zip"
    with zipfile.ZipFile(path) as source, zipfile.ZipFile(tampered, "w") as target:
        for item in source.infolist():
            data = source.read(item.filename)
            target.writestr(item.filename, b"evil" if item.filename.endswith("hello.wav") else data)
    with pytest.raises(BackupError, match="damaged"):
        open_backup(tampered)


def test_unsafe_paths_are_refused(loc, tmp_path):
    bad = tmp_path / "bad.zip"
    manifest = {"format": 1, "files": {"sounds/../../etc/x": "0" * 64}}
    with zipfile.ZipFile(bad, "w") as archive:
        archive.writestr("manifest.json", json.dumps(manifest))
        archive.writestr("sounds/../../etc/x", b"x")
    with pytest.raises(BackupError, match="unsafe"):
        open_backup(bad)


def test_not_a_backup(tmp_path):
    other = tmp_path / "x.zip"
    with zipfile.ZipFile(other, "w") as archive:
        archive.writestr("a.txt", "hi")
    with pytest.raises(BackupError, match="not a Goblin"):
        open_backup(other)
    junk = tmp_path / "junk.zip"
    junk.write_text("nope")
    with pytest.raises(BackupError, match="cannot be read"):
        open_backup(junk)
    with pytest.raises(BackupError, match="No such"):
        open_backup(tmp_path / "missing.zip")


def test_newer_config_version_is_refused(loc, tmp_path):
    backup = open_backup(create_backup(loc, tmp_path / "o"))
    backup.manifest["config_version"] = 99
    with pytest.raises(BackupError, match="newer"):
        restore(backup, loc)


def test_bad_config_in_backup_stops_before_replacing_anything(loc, tmp_path, monkeypatch):
    backup = open_backup(create_backup(loc, tmp_path / "o"))
    loc.config.write_text("config_version: 2\nmine: true\n")
    (loc.sounds / "extra.wav").write_bytes(b"keep")
    monkeypatch.setattr("backup._config_problems", lambda path: ["Error: nope"])
    with pytest.raises(BackupError, match="does not pass"):
        restore(backup, loc)
    assert "mine" in loc.config.read_text() and (loc.sounds / "extra.wav").exists()


def test_auto_backup_keeps_five(loc):
    for i in range(8):
        path = auto_backup(loc, "update")
        assert path is not None
        os.utime(path, (1_000_000 + i, 1_000_000 + i))
    kept = list_backups(loc)
    assert len(kept) == 5
    parts = open_backup(kept[0]).manifest["parts"]
    assert "sounds" in parts and "config" in parts


def test_auto_backup_failure_is_not_an_exception(loc, tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    loc.backups = blocker / "sub"
    assert auto_backup(loc, "update") is None


def test_describe_counts(loc, tmp_path):
    backup = open_backup(create_backup(loc, tmp_path / "o"))
    rows = {part: (a, b) for part, a, b in describe(backup, loc)}
    assert rows["config"] == (1, 1) and rows["sounds"] == (2, 2)
    assert [r[0] for r in describe(backup, loc, only={"data"})] == ["data"]


def test_nothing_to_back_up(tmp_path):
    empty = Locations(tmp_path / "no.yml", tmp_path / "s", tmp_path / "p", tmp_path / "d", tmp_path / "b")
    with pytest.raises(BackupError, match="nothing"):
        create_backup(empty, tmp_path / "o")


def test_cli_backup_and_restore(loc, tmp_path, monkeypatch):
    import main
    from typer.testing import CliRunner
    monkeypatch.setattr("backup.Locations.current", classmethod(lambda cls: loc))
    monkeypatch.setattr(main.service, "service_running", lambda: False)
    monkeypatch.setattr(main.service, "running_elsewhere", lambda: [])
    runner = CliRunner()
    made = runner.invoke(main.app, ["backup", str(tmp_path / "dest"), "--no-sounds"])
    assert made.exit_code == 0, made.output
    archive = next((tmp_path / "dest").glob("*.zip"))
    loc.config.write_text("config_version: 2\nchanged: true\n")
    result = runner.invoke(main.app, ["restore", str(archive), "--yes"])
    assert result.exit_code == 0, result.output
    assert loc.config.read_text() == GOOD_CONFIG
    assert list_backups(loc)            # the safety backup of what was there
    refused = runner.invoke(main.app, ["restore", str(archive), "--only", "nonsense", "--yes"])
    assert refused.exit_code == 2
    declined = runner.invoke(main.app, ["restore", str(archive)], input="n\n")
    assert declined.exit_code == 1 and "Nothing was changed" in declined.output


def test_a_failed_restore_leaves_no_staging_folders_and_changes_nothing(loc, tmp_path, monkeypatch):
    backup = open_backup(create_backup(loc, tmp_path / "o"))
    (loc.sounds / "extra.wav").write_bytes(b"keep me")
    monkeypatch.setattr("backup._config_problems", lambda path: ["Error: nope"])
    with pytest.raises(BackupError):
        restore(backup, loc)
    assert (loc.sounds / "extra.wav").exists()
    assert not [p for p in loc.sounds.parent.iterdir() if ".new-" in p.name or ".old-" in p.name]


def test_automatic_backups_hold_the_plugins(loc):
    names = open_backup(auto_backup(loc, "update")).names
    assert any(n.startswith("plugins/") for n in names) and any(n.startswith("sounds/") for n in names)


def test_automatic_backup_leaves_the_sounds_out_when_there_is_no_room(loc, monkeypatch, capsys):
    import backup
    monkeypatch.setattr(backup.shutil, "disk_usage", lambda p: type("U", (), {"free": 1000})())
    names = open_backup(auto_backup(loc, "update")).names
    assert any(n.startswith("config/") for n in names) and not any(n.startswith("sounds/") for n in names)
    assert "Not enough free space" in capsys.readouterr().err


def test_automatic_backups_are_off_by_default_and_a_restore_says_so(loc, monkeypatch, capsys):
    import config
    import backup
    monkeypatch.undo()                       # the real settings, not the test switch
    monkeypatch.setattr("backup._config_problems", lambda path: [])
    config.Config._instance = object.__new__(config.Config)
    config.Config._instance._config = {}
    try:
        assert backup.auto_settings() == (False, 5, True)
        assert auto_backup(loc, "update") is None and not list(loc.backups.glob("auto-*")) and capsys.readouterr().out == ""
        assert auto_backup(loc, "restore") is None and "not saved first" in capsys.readouterr().out
        config.Config._instance._config = {"backup": {"automatic": True, "keep": 2, "sounds": False}}
        assert backup.auto_settings() == (True, 2, False)
        names = open_backup(auto_backup(loc, "update")).names
        assert any(n.startswith("config/") for n in names) and not any(n.startswith("sounds/") for n in names)
        config.Config._instance._config = {"backup": {"automatic": "yes", "keep": 0}}
        assert backup.auto_settings() == (False, 5, True)             # only a real true turns it on
    finally:
        config.Config._instance = None
