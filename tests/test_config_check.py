import pytest
import typer.testing
import yaml

import config
import config_check
from config_check import ERROR, WARNING, check_data, check_file

GOOD = {
    "config_version": 2,
    "components": {
        "body": {"type": "animatronic", "class": "gs_body"},
        "dealer": {"type": "dispenser", "class": "two_motor_card"},
    },
    "activators": {"coin": {"type": "gpiozero_button", "sequence": "fortune", "trigger_pin": 21}},
    "audio_player": {"sound_banks": {"fortune": {"mode": "random"}}},
    "sequences": {"fortune": [
        {"sound": ["fortune"], "output": "a"},
        {"parallel": [
            {"component": "body", "action": "animate", "args": {"audio_data": "$a"}},
            {"component": "dealer", "action": "dispense", "delay": "$a.starts.fortune"},
        ]},
    ]},
}


def data(**changes):
    """GOOD with some sections replaced (a changed copy), and a sounds folder that exists and has a sound."""
    import copy
    result = copy.deepcopy(GOOD)
    result.update(copy.deepcopy(changes))
    return result


@pytest.fixture(autouse=True)
def sounds(tmp_path):
    (tmp_path / "fortune").mkdir()
    (tmp_path / "fortune" / "a.mp3").write_bytes(b"x")
    GOOD["audio_player"]["sounds_dir"] = str(tmp_path)
    yield tmp_path
    GOOD["audio_player"].pop("sounds_dir", None)


def messages(findings, level=None):
    return [str(f) for f in findings if level is None or f.level == level]


def only(findings, text):
    found = [f for f in findings if text in str(f)]
    assert found, f"no finding with {text!r} in {messages(findings)}"
    return found[0]


def test_a_good_config_has_no_findings():
    assert check_data(data()) == []


def test_a_file_without_a_version_is_a_warning_and_a_newer_one_an_error():
    missing = data()
    del missing["config_version"]
    assert only(check_data(missing), "version 0").level == WARNING
    assert only(check_data(data(config_version=99)), "newer than this release").level == ERROR
    assert only(check_data(data(config_version="one")), "whole number").level == ERROR


def test_unknown_names_get_a_suggestion():
    bad = data(componets={}, update={"chanel": "stable"})
    assert "did you mean 'components'" in str(only(check_data(bad), "componets"))
    assert "did you mean 'channel'" in str(only(check_data(bad), "update.chanel"))
    bad = data()
    bad["activators"]["coin"]["trigger_pn"] = 17
    finding = only(check_data(bad), "trigger_pn")
    assert finding.level == WARNING and "did you mean 'trigger_pin'" in str(finding)


def test_values_are_checked_against_the_types_and_limits_the_component_loads_with():
    bad = data()
    bad["components"]["body"]["arm_pin"] = 99
    bad["components"]["dealer"]["pick_pins"] = "17"
    bad["activators"]["coin"]["trigger_pin"] = "x"
    found = check_data(bad)
    assert only(found, "components.body.arm_pin").level == ERROR
    assert "a list" in str(only(found, "pick_pins"))
    assert only(found, "activators.coin.trigger_pin").level == ERROR


def test_components_must_name_a_real_type_and_class():
    bad = data()
    bad["components"]["a"] = {"type": "dispenser", "class": "two_motor_cards"}
    bad["components"]["b"] = {"type": "dispensor", "class": "x"}
    bad["components"]["c"] = {"type": "dispenser"}
    bad["components"]["d"] = {"class": "x"}
    found = check_data(bad)
    assert "did you mean 'two_motor_card'" in str(only(found, "components.a.class"))
    assert "did you mean 'dispenser'" in str(only(found, "components.b.type"))
    only(found, "components.c")
    only(found, "components.d")


def test_two_things_on_one_gpio_pin_or_servo_channel_are_errors():
    bad = data()
    bad["activators"]["coin"]["trigger_pin"] = 17           # the dealer's first pick pin by default
    bad["components"]["body"]["mouth_pin"] = 0               # the arm's channel
    found = check_data(bad)
    assert "GPIO 17 is also used by" in str(only(found, "GPIO 17"))
    assert "servo channel 0" in str(only(found, "servo channel"))


def test_pins_given_as_text_count_as_the_same_pin():
    bad = data()
    bad["components"]["dealer"] = {"type": "dispenser", "class": "single_stepper"}
    bad["activators"]["coin"]["trigger_pin"] = 17
    assert "GPIO 17" in str(only(check_data(bad), "GPIO 17"))


def test_sequences_are_checked_without_building_anything():
    bad = data()
    bad["sequences"] = {
        "typo": [{"component": "bdy", "action": "animate"}],
        "action": [{"component": "body", "action": "dance"}],
        "arg": [{"component": "body", "action": "animate", "args": {"audio_dat": 1}}],
        "ref": [{"component": "body", "action": "animate", "args": {"audio_data": "$nope"}}],
    }
    bad["activators"] = {}
    found = check_data(bad)
    for name in ("typo", "action", "arg", "ref"):
        assert only(found, f"sequences.{name}").level == ERROR
    assert "no argument" in str(only(found, "sequences.arg"))


def test_activators_must_name_a_sequence_that_exists():
    bad = data()
    bad["activators"]["coin"]["sequence"] = "fortunes"
    assert "did you mean 'fortune'" in str(only(check_data(bad), "activators.coin.sequence"))


def test_sound_banks_a_sequence_plays_must_exist_and_have_sounds(sounds):
    bad = data()
    bad["sequences"]["fortune"][0]["sound"] = ["fortune", "fortunes", "empty/x", "gone"]
    bad["audio_player"]["sound_banks"].update({"empty": {}, "gone": {}})
    (sounds / "empty").mkdir()
    found = check_data(bad)
    assert only(found, "'fortunes'").level == ERROR
    assert only(found, "'empty', which has no sounds").level == WARNING
    assert only(found, "folder for sound bank 'gone'").level == WARNING


def test_bank_settings_are_checked():
    bad = data()
    bad["audio_player"]["sound_banks"]["fortune"] = {"mode": "shuffle", "mouth_track": True}
    found = check_data(bad)
    assert only(found, "mode").level == ERROR
    assert "did you mean 'mouth_tracks'" in str(only(found, "mouth_track"))


def test_a_file_that_is_not_yaml_names_the_line(tmp_path):
    broken = tmp_path / "c.yml"
    broken.write_text("components:\n  a: [unclosed\n")
    (finding,) = check_file(broken)
    assert finding.level == ERROR and "line" in finding.message
    assert "does not exist" in check_file(tmp_path / "none.yml")[0].message
    (finding,) = check_file(_write(tmp_path, "- a list\n"))
    assert "name: value" in finding.message


def _write(tmp_path, text, name="f.yml"):
    path = tmp_path / name
    path.write_text(text)
    return path


def test_the_check_command_reports_and_sets_the_exit_code(tmp_path):
    import main
    run = typer.testing.CliRunner().invoke
    good = _write(tmp_path, yaml.safe_dump(data()), "good.yml")
    assert run(main.app, ["check", "--config", str(good)]).exit_code == 0
    warn = data()
    del warn["config_version"]
    warned = _write(tmp_path, yaml.safe_dump(warn), "warn.yml")
    assert run(main.app, ["check", "--config", str(warned)]).exit_code == 0
    assert run(main.app, ["check", "--config", str(warned), "--strict"]).exit_code == 1
    bad = _write(tmp_path, yaml.safe_dump(data(sequences={"x": [{"component": "nope", "action": "a"}]},
                                                activators={})), "bad.yml")
    result = run(main.app, ["check", "--config", str(bad)])
    assert result.exit_code == 1 and "1 error" in result.output


def test_starting_with_an_error_stops_and_a_warning_does_not(monkeypatch, capsys):
    import main
    bad = data()
    bad["activators"]["coin"]["sequence"] = "nope"
    config.Config._instance = object.__new__(config.Config)
    config.Config._instance._config = bad
    try:
        with pytest.raises(config.ConfigError, match="1 error"):
            main.check_config_or_stop()
        assert "activators.coin.sequence" in capsys.readouterr().out
        warn = data()
        del warn["config_version"]
        config.Config._instance._config = warn
        main.check_config_or_stop()
        assert "Warning" in capsys.readouterr().out
    finally:
        config.Config._instance = None


def test_a_newer_config_version_is_refused_on_load(tmp_path, monkeypatch):
    path = _write(tmp_path, "config_version: 99\n")
    monkeypatch.setattr(config, "CONFIG_PATH", path)
    config.Config._instance = None
    try:
        with pytest.raises(config.ConfigError, match="newer Goblin Speaks"):
            config.Config()
    finally:
        config.Config._instance = None


def test_migrate_adds_the_version_keeps_comments_and_a_backup(tmp_path):
    import main
    path = _write(tmp_path, "# my machine\ncomponents:\n  body:  # the arm\n    type: animatronic\n    class: gs_body\n")
    run = typer.testing.CliRunner().invoke
    result = run(main.app, ["migrate", "--config", str(path)])
    assert result.exit_code == 0 and "from version 0 to 2" in result.output
    text = path.read_text()
    assert text.startswith("# my machine\nconfig_version: 2\n") and "# the arm" in text
    assert (tmp_path / "f.yml.bak").exists()
    assert "already at version 2" in run(main.app, ["migrate", "--config", str(path)]).output
    newer = _write(tmp_path, "config_version: 5\n", "n.yml")
    result = run(main.app, ["migrate", "--config", str(newer)])
    assert result.exit_code == 1 and "newer" in result.output
    assert run(main.app, ["migrate", "--config", str(tmp_path / "none.yml")]).exit_code == 1


def test_saving_keeps_comments_and_a_new_file_starts_at_the_current_version(tmp_path):
    from config_file import ConfigFile
    path = _write(tmp_path, "# keep me\ncomponents:\n  body:\n    type: animatronic   # arm and mouth\n")
    file = ConfigFile(path)
    file.set("components.body", "arm_start", 5)
    file.save()
    text = path.read_text()
    assert "# keep me" in text and "# arm and mouth" in text and "arm_start: 5" in text
    assert "config_version" not in text             # a menu save does not claim a format it has not migrated to
    fresh = tmp_path / "new.yml"
    new = ConfigFile(fresh)
    new.set("update", "channel", "prerelease")
    new.save()
    assert ConfigFile(fresh).version == config.CONFIG_VERSION


def test_the_sample_config_has_no_errors():
    from pathlib import Path
    sample = Path(__file__).resolve().parent.parent / "examples" / "sample-config.yml"
    assert config_check.errors_in(check_file(sample)) == []


def test_update_pin_must_be_a_release_name():
    from config_check import check_data, errors_in
    assert not [f for f in errors_in(check_data({"config_version": 2, "update": {"pin": "v1.2.3"}}))
                if f.path == "update.pin"]
    bad = errors_in(check_data({"config_version": 2, "update": {"pin": "newest"}}))
    assert any(f.path == "update.pin" for f in bad)


def test_sound_steps_and_the_old_audio_form(tmp_path):
    bad = data()
    bad["sequences"]["fortune"].insert(0, {"component": "audio", "action": "play", "args": {"bank_name": "fortune"}})
    assert "no longer a component" in str(only(check_data(bad), "sequences.fortune"))
    odd = data()
    odd["sequences"]["fortune"][0]["sound"] = "fortune/greeting"          # a sound in a bank is fine
    assert not [f for f in check_data(odd) if f.level == ERROR]
    odd["sequences"]["fortune"][0]["sound"] = "fortunes/greeting"
    assert "did you mean 'fortune'" in str(only(check_data(odd), "'fortunes'"))


def test_the_names_audio_and_sounds_are_kept_for_the_machine():
    bad = data()
    bad["components"]["audio"] = {"type": "dispenser", "class": "two_motor_card"}
    assert "keeps for its sound player" in str(only(check_data(bad), "components.audio"))


def test_migrate_turns_audio_steps_into_sound_steps(tmp_path):
    import main
    path = _write(tmp_path, """# my machine
config_version: 1
sequences:
  fortune:   # the main one
    - component: audio
      action: play_sequence
      args:
        sound_types: [pre, fortune]
      output: a
    - parallel:
        - component: audio
          action: play
          args: {bank_name: greet, file_name: hello, block: true}
          delay: 1
        - {component: body, action: animate, args: {audio_data: $a}}
    - component: audio
      action: play
      args: {bank_name: greet, volume: 3}
""")
    result = typer.testing.CliRunner().invoke(main.app, ["migrate", "--config", str(path)])
    assert result.exit_code == 0 and "from version 1 to 2" in result.output
    assert "has no new form" in result.output or "no new form" in result.output       # the odd step is listed
    text = path.read_text()
    assert "# my machine" in text and "# the main one" in text and "config_version: 2" in text
    steps = yaml.safe_load(text)["sequences"]["fortune"]
    assert steps[0] == {"sound": ["pre", "fortune"], "output": "a"}
    assert steps[1]["parallel"][0] == {"sound": "greet/hello", "block": True, "delay": 1}
    assert steps[1]["parallel"][1]["component"] == "body"
    assert steps[2]["component"] == "audio"                         # left for a person to rewrite


def test_backup_settings_are_checked():
    ok = data()
    ok["backup"] = {"automatic": True, "keep": 3, "sounds": False}
    assert not [f for f in check_data(ok) if f.level == ERROR]
    bad = data()
    bad["backup"] = {"automatic": "yes", "keep": 0, "sound": True}
    found = check_data(bad)
    assert only(found, "backup.automatic").level == ERROR and only(found, "backup.keep").level == ERROR
    assert "did you mean 'sounds'" in str(only(found, "backup.sound"))
