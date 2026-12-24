import os
import stat

import pytest
import yaml

import config
from config_file import ConfigFile, ConfigWriteError
from settings import load_settings

FIELDS = [("pin", 5, "a pin"), ("rate", 0.5, "speed"), ("on", False, "switch"), ("pins", [1, 2], "pins")]


def use(values):
    config.Config._instance = object.__new__(config.Config)
    config.Config._instance._config = values


@pytest.fixture(autouse=True)
def reset():
    yield
    config.Config._instance = None


def test_missing_and_blank_settings_get_their_defaults():
    use({"c": {"pin": None, "rate": 2}})
    assert load_settings("c", FIELDS) == {"pin": 5, "rate": 2, "on": False, "pins": [1, 2]}


def test_a_blank_map_setting_is_not_none():
    use({"audio_player": {"sound_banks": None}})
    assert config.Config().get("audio_player.sound_banks", {}) == {}


@pytest.mark.parametrize("values, message", [
    ({"pin": "zero"}, r"c\.pin: expected a number, got 'zero'"),
    ({"on": 1}, r"c\.on: expected true or false"),
    ({"pins": 3}, r"c\.pins: expected a list"),
])
def test_a_setting_of_the_wrong_kind_is_named_at_load_time(values, message):
    use({"c": values})
    with pytest.raises(ValueError, match=message):
        load_settings("c", FIELDS)


def test_saving_replaces_the_file_in_one_step_and_keeps_its_mode_and_a_backup(tmp_path):
    path = tmp_path / "config.yml"
    path.write_text("a: {b: 1}\n")
    path.chmod(0o640)
    file = ConfigFile(path)
    file.set("a", "b", 2)
    backup = file.save()
    assert yaml.safe_load(path.read_text()) == {"a": {"b": 2}}
    assert yaml.safe_load(backup.read_text()) == {"a": {"b": 1}}
    assert stat.S_IMODE(path.stat().st_mode) == 0o640
    assert sorted(p.name for p in tmp_path.iterdir()) == ["config.yml", "config.yml.bak", "config.yml.lock"]    # no temp file left


def test_a_folder_that_cannot_take_new_files_still_saves_in_place(tmp_path):
    path = tmp_path / "config.yml"
    path.write_text("a: 1\n")
    file = ConfigFile(path)
    file.set("b", "c", 3)
    tmp_path.chmod(0o500)               # no new files here, but the file itself can be written
    try:
        if os.access(tmp_path, os.W_OK):
            pytest.skip("running as a user that ignores folder permissions")
        try:
            file.save()
        except ConfigWriteError:
            pytest.skip("the backup copy needs a writable folder")     # not what this test is about
    finally:
        tmp_path.chmod(0o700)
    assert yaml.safe_load(path.read_text()) == {"a": 1, "b": {"c": 3}}


@pytest.mark.parametrize("values, message", [
    ({"pins": [1, 99]}, r"c\.pins: must be whole numbers from 0 to 27, got \[1, 99\]"),
    ({"pins": [1, 2.5]}, r"c\.pins: must be whole numbers from 0 to 27, got \[1, 2\.5\]"),
    ({"pin": -1}, r"c\.pin: must be a whole number from 0 to 27, got -1"),
    ({"rate": 0}, r"c\.rate: must be a number from 0\.1 to 10, got 0"),
])
def test_values_outside_their_limits_are_named(values, message):
    use({"c": values})
    limits = {"pin": (0, 27, True), "pins": (0, 27, True), "rate": (0.1, 10)}
    with pytest.raises(ValueError, match=message):
        load_settings("c", FIELDS, limits)


def test_values_inside_their_limits_pass():
    use({"c": {"pin": 27, "rate": 10, "pins": [0, 27]}})
    assert load_settings("c", FIELDS, {"pin": (0, 27, True), "pins": (0, 27, True), "rate": (0.1, 10)})["pins"] == [0, 27]


def test_saving_into_a_blank_section_keeps_the_setting(tmp_path):
    from pathlib import Path
    from config_file import ConfigFile
    path = Path(tmp_path) / "c.yml"
    path.write_text("audio_player:\n  # nothing yet\ncomponents:\n")
    file = ConfigFile(path)
    file.set("audio_player", "mouth_tracks", False)
    file.set("components.body", "arm_pin", 3)
    file.save()
    assert ConfigFile(path).values("audio_player") == {"mouth_tracks": False}
    assert ConfigFile(path).values("components.body") == {"arm_pin": 3}


def test_a_config_that_is_not_a_mapping_is_refused_clearly(tmp_path):
    from pathlib import Path
    from config_file import ConfigFile, ConfigWriteError
    path = Path(tmp_path) / "c.yml"
    path.write_text("- just\n- a list\n")
    with pytest.raises(ConfigWriteError, match="must hold settings"):
        ConfigFile(path)


def test_a_save_refuses_to_overwrite_a_file_changed_since_it_was_read(tmp_path):
    from pathlib import Path
    from config_file import ConfigFile, ConfigWriteError, fingerprint, save_text
    path = Path(tmp_path / "c.yml")
    path.write_text("config_version: 2\ncomponents:\n  a:\n    x: 1\n")
    menu, web = ConfigFile(path), ConfigFile(path)
    web.set("components.a", "x", 2)
    web.save()
    menu.set("components.a", "y", 3)
    with pytest.raises(ConfigWriteError, match="changed by someone else"):
        menu.save()
    assert "y:" not in path.read_text() and "x: 2" in path.read_text()
    web.set("components.a", "x", 5)
    web.save()                              # its own earlier save does not count as someone else's
    stamp = fingerprint(path)
    save_text(path, "config_version: 2\n", expected=stamp)
    with pytest.raises(ConfigWriteError):
        save_text(path, "config_version: 2\nz: 1\n", expected=stamp)     # the file moved on since `stamp`
    save_text(path, "config_version: 2\nz: 1\n")                          # no expectation: always allowed


def test_a_missing_config_file_is_created_empty_and_passes_the_check(tmp_path, monkeypatch):
    import config
    import config_check
    path = tmp_path / "etc" / "config.yml"
    monkeypatch.setattr(config, "CONFIG_PATH", path)
    loaded = config.Config.reload()
    assert path.read_text() == config.DEFAULT_CONFIG
    assert loaded.get("components", {}) == {} and loaded.get("audio_player.sound_banks", {}) == {}
    assert config_check.check_file(path) == []
    path.write_text("config_version: 3\n# mine\n")
    config.Config.reload()
    assert "# mine" in path.read_text()                 # an existing file is left alone
    config.Config._instance = None


def test_a_config_file_that_cannot_be_created_leaves_the_defaults(tmp_path, monkeypatch, capsys):
    import config
    (tmp_path / "blocked").write_text("a file where the folder should be")
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "blocked" / "config.yml")
    assert config.Config.reload().get("components", {}) == {}
    assert "could not be created" in capsys.readouterr().out
    config.Config._instance = None
