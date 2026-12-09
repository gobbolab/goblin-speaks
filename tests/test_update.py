import pytest
import typer

import config
import update
from src import config as src_config


def set_config(values):
    for cls in (config.Config, src_config.Config):
        cls._instance = object.__new__(cls)
        cls._instance._config = values


@pytest.fixture(autouse=True)
def reset():
    yield
    config.Config._instance = src_config.Config._instance = None


@pytest.mark.parametrize("values, channel", [
    ({}, "stable"),
    ({"update": {}}, "stable"),
    ({"update": {"channel": "stable"}}, "stable"),
    ({"update": {"channel": "prerelease"}}, "prerelease"),
    ({"update": {"channel": " Prerelease "}}, "prerelease"),
])
def test_channel_comes_from_the_config_and_defaults_to_stable(values, channel):
    set_config(values)
    assert update.update_channel() == channel


def test_unknown_channel_is_refused(capsys):
    set_config({"update": {"channel": "nightly"}})
    with pytest.raises(typer.Exit):
        update.update_channel()
    assert "'stable' or 'prerelease'" in capsys.readouterr().out


@pytest.mark.parametrize("values, channel", [({}, "stable"), ({"update": {"channel": "prerelease"}}, "prerelease")])
def test_update_hands_the_channel_to_the_installer(monkeypatch, values, channel):
    set_config(values)
    commands = []
    monkeypatch.setattr(update.subprocess, "run", lambda command, **kwargs: commands.append(command))
    with pytest.raises(SystemExit):
        update.perform_update()
    assert commands[0].endswith(f"| sudo GOBLIN_CHANNEL={channel} bash")


def test_a_bad_channel_runs_nothing(monkeypatch):
    set_config({"update": {"channel": "x"}})
    monkeypatch.setattr(update.subprocess, "run", lambda *a, **k: pytest.fail("ran the installer"))
    with pytest.raises(typer.Exit):
        update.perform_update()
