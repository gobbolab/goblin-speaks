import subprocess
import sys
import types

import pytest
import typer

sys.modules.setdefault("pygame", types.ModuleType("pygame"))

import service
from audio.audio_player import AudioPlayer


def test_audio_submenu_plays_chosen_bank_until_back(monkeypatch, capsys):
    player = object.__new__(AudioPlayer)
    player._banks = {"activation": [1], "show": [1, 2]}
    played = []
    player.play = played.append
    answers = iter(["2", "9", "1", "0"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    player.test()
    assert played == ["show", "activation"]
    assert "Play show (2 sounds)" in capsys.readouterr().out


class FakeTmux:
    def __init__(self, running=False, survives=True):
        self.running, self.survives, self.commands = running, survives, []

    def __call__(self, command, **kwargs):
        self.commands.append(command)
        code, err = 0, ""
        if "has-session" in command:
            code = 0 if self.running else 1
            err = "" if self.running else "no server running on /tmp/tmux-1001/default"

        elif "new-session" in command:
            self.running = self.survives
        elif "kill-session" in command:
            self.running = False
        return subprocess.CompletedProcess(command, code, "", err)


@pytest.fixture
def tmux(monkeypatch):
    def _install(user="goblin", **state):
        fake = FakeTmux(**state)
        monkeypatch.setattr(service.subprocess, "run", fake)
        monkeypatch.setattr(service.getpass, "getuser", lambda: user)
        monkeypatch.setattr(service.time, "sleep", lambda seconds: None)
        return fake
    return _install


def test_start_then_stop(tmux):
    fake = tmux()
    service.start()
    assert fake.running
    assert ["tmux", "new-session", "-d", "-s", "goblin", "/bin/bash", service.LAUNCHER] in fake.commands
    service.stop()
    assert not fake.running


def test_start_when_running_does_nothing(tmux):
    fake = tmux(running=True)
    service.start()
    assert not any("new-session" in command for command in fake.commands)


def test_start_reports_early_exit(tmux):
    tmux(survives=False)
    with pytest.raises(typer.Exit):
        service.start()


def test_other_users_go_through_sudo(tmux):
    fake = tmux(user="james", running=True)
    service.stop()
    assert all(command[:3] == ["sudo", "-u", "goblin"] for command in fake.commands)


def test_sudo_failure_is_reported_not_treated_as_stopped(monkeypatch, capsys):
    def refuse(command, **kwargs):
        return subprocess.CompletedProcess(command, 1, "", "sudo: a password is required")
    monkeypatch.setattr(service.subprocess, "run", refuse)
    monkeypatch.setattr(service.getpass, "getuser", lambda: "james")
    with pytest.raises(typer.Exit):
        service.stop()
    assert "password is required" in capsys.readouterr().out
