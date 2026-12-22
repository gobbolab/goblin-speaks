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


# ----- named versions, going back, pinning -----

RELEASES = [{"tag": "v1.2.0", "prerelease": True, "date": "2026-12-01", "has_deb": True},
            {"tag": "v1.1.0", "prerelease": False, "date": "2026-11-01", "has_deb": True},
            {"tag": "v1.0.0", "prerelease": False, "date": "2026-10-01", "has_deb": False}]


@pytest.fixture
def installer(monkeypatch, tmp_path):
    script = tmp_path / "setup.sh"
    script.write_text("#!/bin/bash\n")
    commands = []
    monkeypatch.setattr(update.subprocess, "run", lambda command, **kwargs: commands.append(command))
    monkeypatch.setattr(update, "INSTALLED_SETUP", str(script))
    monkeypatch.setattr(update, "fetch_releases", lambda: RELEASES)
    monkeypatch.setattr(update, "installed_version", lambda: "v1.2.0")
    return commands


def test_named_version_is_confirmed_and_handed_to_the_installer(installer, capsys):
    set_config({})
    with pytest.raises(SystemExit):
        update.perform_update(version="1.1.0", yes=True)
    assert installer[0][:4] == ["sudo", "env", "GOBLIN_CHANNEL=stable", "GOBLIN_VERSION=v1.1.0"]
    assert "v1.2.0 -> v1.1.0" in capsys.readouterr().out


def test_declining_changes_nothing(installer, monkeypatch):
    set_config({})
    monkeypatch.setattr(update.typer, "confirm", lambda *a, **k: False)
    with pytest.raises(typer.Exit):
        update.perform_update(version="v1.1.0")
    assert installer == []


@pytest.mark.parametrize("version", ["v9.9.9", "v1.0.0"])      # unknown, and a release without a package
def test_unknown_version_is_refused(installer, version, capsys):
    set_config({})
    with pytest.raises(typer.Exit):
        update.perform_update(version=version, yes=True)
    assert installer == [] and "no release" in capsys.readouterr().out


def test_bad_version_text(installer):
    set_config({})
    with pytest.raises(typer.Exit):
        update.perform_update(version="latest; rm -rf /", yes=True)
    assert installer == []


def test_pin_holds_the_update_to_one_release(installer, monkeypatch):
    set_config({"update": {"pin": "v1.1.0"}})
    monkeypatch.setattr(update.typer, "confirm", lambda *a, **k: True)
    with pytest.raises(SystemExit):
        update.perform_update()
    assert "GOBLIN_VERSION=v1.1.0" in installer[0]


def test_previous_uses_the_install_log(installer, tmp_path):
    set_config({})
    update.versions_log_path().parent.mkdir(parents=True, exist_ok=True)
    update.versions_log_path().write_text("2026-10-01T00:00:00Z 1.0.5\n2026-11-01T00:00:00Z 1.1.0\n"
                                          "2026-12-01T00:00:00Z 1.2.0\n")
    assert update.previous_version() == "v1.1.0"
    with pytest.raises(SystemExit):
        update.perform_update(previous=True, yes=True)
    assert "GOBLIN_VERSION=v1.1.0" in installer[0]


def test_previous_without_a_log(installer, capsys):
    set_config({})
    with pytest.raises(typer.Exit):
        update.perform_update(previous=True, yes=True)
    assert "no earlier version" in capsys.readouterr().out


def test_a_kept_copy_needs_no_network(installer, monkeypatch, tmp_path):
    set_config({})
    cache = tmp_path / "_cache"
    cache.mkdir()
    (cache / "goblin-speaks_1.0.9_arm64.deb").write_text("x")
    monkeypatch.setattr(update, "fetch_releases", lambda: (_ for _ in ()).throw(ConnectionError("offline")))
    with pytest.raises(SystemExit):
        update.perform_update(version="v1.0.9", yes=True)
    assert "GOBLIN_VERSION=v1.0.9" in installer[0]


def test_list(installer, capsys):
    set_config({"update": {"pin": "v1.1.0"}})
    update.perform_update(list_only=True)
    out = capsys.readouterr().out
    assert "v1.2.0" in out and "installed" in out and "pinned" in out and "v1.0.0" not in out



def test_junk_lines_in_the_install_log_are_skipped():
    update.versions_log_path().parent.mkdir(parents=True, exist_ok=True)
    update.versions_log_path().write_text("2026-10-01T00:00:00Z 1.0.5\n2026-10-02T00:00:00Z unknown\nnonsense\n")
    assert update.installed_history() == ["v1.0.5"]
