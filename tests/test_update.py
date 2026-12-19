import pytest
import typer

import config
import update


def set_config(values):
    for cls in (config.Config,):
        cls._instance = object.__new__(cls)
        cls._instance._config = values


@pytest.fixture(autouse=True)
def reset():
    yield
    config.Config._instance = None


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
    monkeypatch.setattr(update, "INSTALLED_SETUP", "/nonexistent/setup.sh")
    with pytest.raises(SystemExit):
        update.perform_update()
    download, install = commands
    assert download[:3] == ["curl", "-fsSL", "-o"] and download[-1] == update.SETUP_URL
    assert install[:5] == ["sudo", "env", f"GOBLIN_CHANNEL={channel}", "bash", download[3]]      # the file that was downloaded


def test_an_installed_installer_is_used_without_downloading(monkeypatch, tmp_path):
    set_config({})
    script = tmp_path / "setup.sh"
    script.write_text("#!/bin/bash\n")
    commands = []
    monkeypatch.setattr(update.subprocess, "run", lambda command, **kwargs: commands.append(command))
    monkeypatch.setattr(update, "INSTALLED_SETUP", str(script))
    with pytest.raises(SystemExit):
        update.perform_update()
    assert commands == [["sudo", "env", "GOBLIN_CHANNEL=stable", "bash", str(script)]]


def test_a_failed_download_does_not_run_anything_and_leaves_no_file(monkeypatch, capsys):
    import os
    set_config({})
    files = []

    def run(command, **kwargs):
        if command[0] != "curl":
            pytest.fail("ran the installer after a failed download")
        files.append(command[3])
        raise update.subprocess.CalledProcessError(22, command)
    monkeypatch.setattr(update.subprocess, "run", run)
    monkeypatch.setattr(update, "INSTALLED_SETUP", "/nonexistent/setup.sh")
    with pytest.raises(typer.Exit):
        update.perform_update()
    assert "Downloading the update script failed" in capsys.readouterr().out
    assert not os.path.exists(files[0])


def test_a_bad_channel_runs_nothing(monkeypatch):
    set_config({"update": {"channel": "x"}})
    monkeypatch.setattr(update.subprocess, "run", lambda *a, **k: pytest.fail("ran the installer"))
    with pytest.raises(typer.Exit):
        update.perform_update()
