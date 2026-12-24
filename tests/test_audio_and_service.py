import signal
import subprocess
import sys
import types
from pathlib import Path

import pytest
import typer

sys.modules.setdefault("pygame", types.ModuleType("pygame"))

import service
from audio.audio_player import AudioPlayer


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
        monkeypatch.setattr(service, "_leftovers", lambda: [])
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


def fake_proc(tmp_path, monkeypatch, **commands):
    for pid, args in commands.items():
        folder = tmp_path / pid[1:]
        folder.mkdir()
        (folder / "cmdline").write_bytes(b"\0".join(a.encode() for a in args) + b"\0")
    monkeypatch.setattr(service, "PROC", tmp_path)


def test_leftovers_are_only_other_run_and_menu_processes(tmp_path, monkeypatch):
    fake_proc(tmp_path, monkeypatch,
              p11=["/usr/local/bin/goblin-speaks", "menu"],
              p12=["/opt/goblin-speaks/goblin-speaks", "run"],
              p13=["/usr/local/bin/goblin-speaks", "stop"],
              p14=["sudo", "goblin-speaks", "menu"],
              p15=["vim", "run"],
              p16=["/usr/local/bin/goblin-speaks", "plugin", "dispenser", "run"],
              p17=["/usr/local/bin/goblin-speaks", "--help", "menu"])
    assert sorted(service._leftovers()) == [11, 12, 17]


def test_inside_session_is_true_only_in_the_services_own_tmux_session(monkeypatch):
    class Result:
        returncode, stdout = 0, "goblin\n"
    monkeypatch.setattr(service.subprocess, "run", lambda *a, **k: Result)
    monkeypatch.delenv("TMUX", raising=False)
    assert service.inside_session() is False        # not in tmux at all
    monkeypatch.setenv("TMUX", "/tmp/tmux-1/default,1,0")
    assert service.inside_session() is True
    Result.stdout = "work\n"
    assert service.inside_session() is False


@pytest.mark.parametrize("ignores_sigterm", [False, True])
def test_stop_ends_a_menu_left_outside_tmux(tmux, monkeypatch, capsys, ignores_sigterm):
    leftovers = service._leftovers
    tmux()
    monkeypatch.setattr(service, "_leftovers", leftovers)
    alive, sent = {42}, []

    def kill(pid, signum):
        sent.append(signum)
        if signum == signal.SIGKILL or (signum == signal.SIGTERM and not ignores_sigterm):
            alive.discard(pid)
    monkeypatch.setattr(service, "_leftovers", lambda: sorted(alive))
    monkeypatch.setattr(service.os, "kill", kill)
    monkeypatch.setattr(service, "STOP_TIMEOUT_S", 0)
    service.stop()
    assert not alive
    assert (signal.SIGKILL in sent) == ignores_sigterm
    assert "Goblin Speaks stopped." in capsys.readouterr().out


def test_a_launcher_process_around_this_one_is_not_another_copy(tmp_path, monkeypatch):
    fake_proc(tmp_path, monkeypatch,
              p21=["/opt/goblin-speaks/goblin-speaks", "menu"],        # the packaged app's launcher, our parent
              p22=["/opt/goblin-speaks/goblin-speaks", "run"])
    monkeypatch.setattr(service.os, "getpid", lambda: 30)
    for pid, parent in ((30, 21), (21, 1)):
        folder = tmp_path / str(pid)
        folder.mkdir(exist_ok=True)
        (folder / "stat").write_text(f"{pid} (goblin-speaks) S {parent} 1 1 0")
    assert service.running_elsewhere() == [22]


def test_no_tmux_socket_since_boot_counts_as_not_running(monkeypatch):
    error = "error connecting to /tmp/tmux-1001/default (No such file or directory)\n"
    monkeypatch.setattr(service, "_tmux", lambda *args: type("R", (), {"returncode": 1, "stderr": error})())
    assert service._running() is False


def test_the_service_ends_any_other_copy_before_it_starts():
    unit = (Path(__file__).resolve().parent.parent / "linux" / "goblin.service").read_text()
    assert unit.index("ExecStartPre=-/opt/goblin-speaks/goblin-speaks stop") < unit.index("ExecStart=/usr/bin/tmux")
