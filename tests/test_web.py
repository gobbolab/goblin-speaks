import http.client
import json
import threading
import time
import zipfile

import pytest

import config
from config_check import check_data
from plays import PlayLog
from test_actions import AdjustAction, LipSyncAction
from web import auth
from web.controller import Controller
from web.logbus import LogBus
from web.server import WebServer, WebSettings, host_allowed


# ---------------------------------------------------------------------------------------------- fakes

class Servo:
    angle = None
    actuation_range = 180


class Thing:
    """A component with a plain action, a stoppable one, a servo screen and settings."""
    def __init__(self):
        self.servo = Servo()
        self.spun = []

    def status(self):
        return "beam clear"

    def config_fields(self):
        return [("speed", 5, "How fast"), ("name", "x", "A name"), ("on", True, "Switch")]

    def config_limits(self):
        return {"speed": (1, 10, True)}

    def test_actions(self):
        from test_actions import Action

        def spin(stop):
            while not stop.is_set():
                time.sleep(0.01)
            self.spun.append("stopped")
        return [Action("Beep", lambda: print("beeped")), Action("Spin", spin, stoppable=True),
                Action("Terminal", lambda: None, interactive=True),
                AdjustAction("Adjust", self.servo, "Servo", 90, [("c", "closed", "closed_angle", 10)], channel=3)]


class Player:
    sequence_names = ["fortune"]
    running = None

    def __init__(self, plays):
        self.components = {"thing": Thing()}
        self.plays = plays
        self.played = []

    def play(self, name, source="menu"):
        self.played.append((name, source))
        self.plays.finish(self.plays.start(name, source), "finished")

    def status(self):
        return self.plays.status_text()

    def _check(self, sequence):
        if {"bad": 1} in sequence.get("blocks", []):
            raise ValueError("Block 1: nope")

    def run_draft(self, sequence, label="draft"):
        self.played.append(("draft", sequence))

    def stop_current(self):
        self.stopped_current = True

    def shutdown(self):
        pass


@pytest.fixture
def machine(tmp_path):
    plays = PlayLog(tmp_path / "plays.db")
    path = tmp_path / "config.yml"
    path.write_text("config_version: 2\ncomponents:\n  thing:\n    speed: 5  # comment\n")
    holder = {"player": Player(plays), "reloads": 0, "fail": False}

    def reloader(old):
        holder["reloads"] += 1
        if holder["fail"]:
            holder["fail"] = False
            raise RuntimeError("pins busy")
        holder["player"] = Player(plays)
        return holder["player"]

    holder["controller"] = Controller(lambda: holder["player"], reloader, path)
    holder["path"], holder["plays"] = path, plays
    yield holder
    plays.close()


def set_web(values):
    config.Config._instance = object.__new__(config.Config)
    config.Config._instance._config = {"web": values}


@pytest.fixture(autouse=True)
def reset_config():
    yield
    config.Config._instance = None


def start(machine, **web):
    set_web({"bind": "127.0.0.1", "port": 0, **web})
    server = WebServer(WebSettings(), machine["controller"], LogBus())
    server.start()
    machine["server"] = server
    return server


@pytest.fixture
def server(machine):
    server = start(machine)
    yield server
    server.stop()


def call(server, method, path, body=None, headers=None, raw=None, host=None):
    conn = http.client.HTTPConnection("127.0.0.1", server.port, timeout=10)
    head = {"X-Goblin": "1", **(headers or {})}
    if host:
        head["Host"] = host
    data = raw
    if body is not None:
        data = json.dumps(body)
        head["Content-Type"] = "application/json"
    conn.request(method, path, body=data, headers=head)
    response = conn.getresponse()
    payload = response.read()
    conn.close()
    try:
        return response.status, json.loads(payload), response
    except ValueError:
        return response.status, payload, response


# ---------------------------------------------------------------------------------------------- security

def test_host_check():
    settings = type("S", (), {"hosts": ["goblin.example.org"]})()
    for good in ("192.168.1.5:8080", "[::1]:8080", "localhost", "goblin.local:8080", "goblin.example.org"):
        assert host_allowed(good, settings), good
    for bad in ("evil.com", "evil.com:8080", "", None):
        assert not host_allowed(bad, settings), bad


def test_rebinding_host_is_refused(server):
    status, data, _ = call(server, "GET", "/api/session", host="evil.example.com")
    assert status == 403 and "not one this machine answers to" in data["error"]


def test_changes_need_the_custom_header_and_a_matching_origin(server):
    conn = http.client.HTTPConnection("127.0.0.1", server.port)
    conn.request("POST", "/api/stop", body="{}")             # no X-Goblin header
    assert conn.getresponse().status == 403
    status, _, _ = call(server, "POST", "/api/stop", {}, headers={"Origin": "http://evil.example.com"})
    assert status == 403
    status, _, _ = call(server, "POST", "/api/stop", {}, headers={"Origin": f"http://127.0.0.1:{server.port}"})
    assert status == 200


def test_the_machine_has_the_title_the_config_gives_it(server):
    config.Config._instance._config = {"web": {"title": "Lobby goblin"}}
    assert call(server, "GET", "/api/state")[1]["title"] == "Lobby goblin"
    config.Config._instance._config = {}
    assert call(server, "GET", "/api/state")[1]["title"] == ""
    assert any(f.path == "web.title" for f in check_data({"config_version": 3, "web": {"title": 5}}))


def test_page_and_banner(server):
    status, page, response = call(server, "GET", "/")
    assert status == 200 and b"Goblin Speaks" in page
    assert "frame-ancestors 'none'" in response.getheader("Content-Security-Policy")
    status, info, _ = call(server, "GET", "/api/session")
    assert info["auth"] == "none" and info["banner"] and info["logged_in"]


def test_password_mode(machine):
    server = start(machine, auth="password", password_hash=auth.hash_password("correct horse"))
    try:
        assert call(server, "GET", "/api/state")[0] == 401
        assert call(server, "GET", "/api/session")[1]["banner"] is None
        assert call(server, "POST", "/api/login", {"password": "nope"})[0] == 401
        status, _, response = call(server, "POST", "/api/login", {"password": "correct horse"})
        assert status == 200
        cookie = response.getheader("Set-Cookie")
        assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
        session = {"Cookie": cookie.split(";")[0]}
        assert call(server, "GET", "/api/state", headers=session)[0] == 200
        call(server, "POST", "/api/logout", {}, headers=session)
        assert call(server, "GET", "/api/state", headers=session)[0] == 401
    finally:
        server.stop()


def test_login_is_throttled(machine):
    server = start(machine, auth="password", password_hash=auth.hash_password("right-password"))
    try:
        codes = [call(server, "POST", "/api/login", {"password": "wrong"})[0] for _ in range(6)]
        assert codes[:5] == [401] * 5 and codes[5] == 429
        assert call(server, "POST", "/api/login", {"password": "right-password"})[0] == 429
    finally:
        server.stop()


def test_password_hash_and_throttle_units():
    stored = auth.hash_password("secret")
    assert auth.check_password("secret", stored) and not auth.check_password("Secret", stored)
    assert not auth.check_password("x", "garbage")
    now = [0]
    throttle = auth.Throttle(allowed=2, lock_seconds=60, clock=lambda: now[0])
    throttle.failed("a")
    throttle.failed("a")
    assert throttle.wait_time("a") == 60 and throttle.wait_time("b") == 0
    now[0] = 61
    assert throttle.wait_time("a") == 0


# ---------------------------------------------------------------------------------------------- control

def test_state_and_running_actions(server, machine, capsys):
    state = call(server, "GET", "/api/state")[1]
    names = [e["name"] for e in state["entries"]]
    assert names == ["Sequences", "thing"]
    kinds = [a["kind"] for a in state["entries"][1]["actions"]]
    assert kinds == ["run", "run", "terminal", "servo", "config"]
    assert call(server, "POST", "/api/run", {"entry": "Sequences", "index": 0})[0] == 200
    time.sleep(0.2)
    assert machine["player"].played == [("fortune", "web")]
    assert call(server, "POST", "/api/run", {"entry": "thing", "index": 2})[0] == 400      # needs a terminal
    assert call(server, "POST", "/api/run", {"entry": "thing", "index": 3})[0] == 400      # has its own page
    assert call(server, "POST", "/api/run", {"entry": "nothing", "index": 0})[0] == 404


def test_stoppable_action_blocks_others_until_stopped(server, machine):
    assert call(server, "POST", "/api/run", {"entry": "thing", "index": 1})[0] == 200
    time.sleep(0.1)
    status, data, _ = call(server, "POST", "/api/run", {"entry": "thing", "index": 0})
    assert status == 409 and "Spin" in data["error"]
    call(server, "POST", "/api/stop", {})
    time.sleep(0.2)
    assert machine["player"].components["thing"].spun == ["stopped"]
    assert call(server, "POST", "/api/run", {"entry": "thing", "index": 0})[0] == 200


def test_hardware_refused_while_a_sequence_plays(server, machine):
    machine["player"].running = "fortune"
    assert call(server, "POST", "/api/run", {"entry": "thing", "index": 0})[0] == 409
    assert call(server, "POST", "/api/servo/go", {"entry": "thing", "index": 3, "angle": 10})[0] == 409


def test_stats_mark_and_csv(server, machine):
    call(server, "POST", "/api/run", {"entry": "Sequences", "index": 0})
    time.sleep(0.2)
    assert call(server, "POST", "/api/mark", {"label": "refill"})[0] == 200
    stats = call(server, "GET", "/api/stats")[1]
    assert stats["total"] == 1 and stats["since_refill"] == 0
    status, body, _ = call(server, "GET", "/api/plays.csv")
    assert status == 200 and b"started_at_utc" in body
    assert call(server, "POST", "/api/mark", {"label": " "})[0] == 400


def test_log_endpoint(server):
    server.bus.write("one\ntwo\n")
    data = call(server, "GET", "/api/log?since=1")[1]
    assert data["lines"] == [[2, "two"]] and data["last"] == 2


def test_log_stream_delivers_lines(server):
    conn = http.client.HTTPConnection("127.0.0.1", server.port, timeout=10)
    conn.request("GET", "/api/log/stream?since=0", headers={"X-Goblin": "1"})
    response = conn.getresponse()
    assert response.status == 200
    threading.Timer(0.2, lambda: server.bus.write("hello stream\n")).start()
    chunk = response.fp.readline() + response.fp.readline()
    assert b"hello stream" in chunk
    conn.close()


# ---------------------------------------------------------------------------------------------- settings

def test_component_settings_round_trip_keeps_comments(server, machine):
    data = call(server, "GET", "/api/config/component/thing")[1]
    rows = {r["key"]: r for r in data["settings"]}
    assert rows["speed"]["value"] == 5 and rows["speed"]["limit"] == [1, 10, True] and not rows["name"]["set"]
    status, result, _ = call(server, "PUT", "/api/config/component/thing", {"values": {"speed": 7, "name": "y"}})
    assert status == 200 and machine["reloads"] == 1
    text = machine["path"].read_text()
    assert "speed: 7" in text and "# comment" in text and "name: y" in text
    assert machine["path"].with_name("config.yml.bak").exists()
    call(server, "PUT", "/api/config/component/thing", {"reset": ["name"]})
    assert "name:" not in machine["path"].read_text()


@pytest.mark.parametrize("values", [{"speed": 99}, {"speed": "fast"}, {"on": 3}, {"speed": 2.5}])
def test_bad_settings_are_refused_before_saving(server, machine, values):
    before = machine["path"].read_text()
    status, data, _ = call(server, "PUT", "/api/config/component/thing", {"values": values})
    assert status == 400 and machine["path"].read_text() == before and machine["reloads"] == 0


def test_failed_reload_puts_the_old_config_back(server, machine):
    before = machine["path"].read_text()
    machine["fail"] = True
    status, data, _ = call(server, "PUT", "/api/config/component/thing", {"values": {"speed": 9}})
    assert status == 400 and "previous config was put back" in data["error"]
    assert machine["path"].read_text() == before and machine["reloads"] == 2


def test_config_text_check_and_save(server, machine):
    assert call(server, "GET", "/api/config/text")[1]["text"] == machine["path"].read_text()
    bad = call(server, "POST", "/api/config/check", {"text": "config_version: 2\nsequences: 5\n"})[1]
    assert not bad["ok"] and bad["findings"]
    assert not call(server, "POST", "/api/config/check", {"text": "a: [unclosed"})[1]["ok"]
    before = machine["path"].read_text()
    assert call(server, "PUT", "/api/config/text", {"text": "config_version: 2\nsequences: 5\n"})[0] == 400
    assert machine["path"].read_text() == before
    good = "config_version: 2\n# my note\nsequences: {}\n"
    assert call(server, "PUT", "/api/config/text", {"text": good})[0] == 200
    assert machine["path"].read_text() == good and machine["reloads"] == 1


def test_servo_go_and_save(server, machine):
    info = call(server, "GET", "/api/servo?entry=thing&index=3")[1]
    assert info["angle"] == 90 and info["marks"][0]["config_key"] == "closed_angle" and info["channel"] == 3
    assert call(server, "POST", "/api/servo/go", {"entry": "thing", "index": 3, "angle": 400})[1]["angle"] == 180
    assert machine["player"].components["thing"].servo.angle == 180
    assert call(server, "POST", "/api/servo/go", {"entry": "thing", "index": 3, "angle": "x"})[0] == 400
    assert call(server, "POST", "/api/servo/save", {"entry": "thing", "index": 3, "marked": {"other": 5}})[0] == 400
    assert call(server, "POST", "/api/servo/save", {"entry": "thing", "index": 3, "marked": {"closed_angle": 33}})[0] == 200
    assert "closed_angle: 33" in machine["path"].read_text()


# ---------------------------------------------------------------------------------------------- sounds

class Bank:
    def __init__(self, directory):
        self.directory, self.mode, self.makes_mouth_tracks, self.files, self.rescanned = directory, "random", True, [], 0

    def rescan(self):
        """Like the real bank: lists the files it can read (a file named *bad* cannot be decoded)."""
        import os
        self.rescanned += 1
        self.files = [(n, os.path.join(self.directory, n), object()) for n in sorted(os.listdir(self.directory))
                      if n.lower().endswith((".wav", ".mp3", ".flac")) and "bad" not in n]

    def mouth_levels(self, sound):
        return None


class Audio:
    def __init__(self, directory):
        self.banks = {"greetings": Bank(directory)}
        self.stopped = 0

    bank_names = property(lambda self: list(self.banks))

    def bank(self, name):
        return self.banks[name]

    def stop(self):
        self.stopped += 1


@pytest.fixture
def audio(machine, tmp_path):
    folder = tmp_path / "sounds" / "greetings"
    audio = Audio(str(folder))
    machine["player"].audio = audio
    machine["controller"]._entries_for = None
    return audio


def test_upload_and_download_sounds(server, audio, tmp_path):
    ok = call(server, "PUT", "/api/sounds/upload?bank=greetings&file=hello.wav", raw=b"RIFFdata")
    assert ok[0] == 200 and (tmp_path / "sounds" / "greetings" / "hello.wav").read_bytes() == b"RIFFdata"
    assert audio.banks["greetings"].rescanned == 1
    assert [f[0] for f in audio.banks["greetings"].files] == ["hello.wav"]
    status, body, _ = call(server, "GET", "/api/sounds/file?bank=greetings&file=hello.wav")
    assert status == 200 and body == b"RIFFdata"
    assert call(server, "GET", "/api/sounds/file?bank=greetings&file=..%2F..%2Fconfig.yml")[0] == 404


def test_an_undecodable_upload_is_refused_and_removed(server, audio, tmp_path):
    folder = tmp_path / "sounds" / "greetings"
    status, body, _ = call(server, "PUT", "/api/sounds/upload?bank=greetings&file=bad.mp3", raw=b"junk")
    assert status == 400 and "could not be read" in body["error"]
    assert not (folder / "bad.mp3").exists()
    call(server, "PUT", "/api/sounds/upload?bank=greetings&file=good.wav", raw=b"one")
    assert call(server, "PUT", "/api/sounds/upload?bank=greetings&file=bad.wav", raw=b"x")[0] == 400
    assert [f[0] for f in audio.banks["greetings"].files] == ["good.wav"]


def test_delete_a_sound(server, audio, tmp_path):
    folder = tmp_path / "sounds" / "greetings"
    call(server, "PUT", "/api/sounds/upload?bank=greetings&file=a.wav", raw=b"one")
    call(server, "PUT", "/api/sounds/upload?bank=greetings&file=b.wav", raw=b"two")
    (folder / "a.mouth.json").write_text("[0.5]")
    assert call(server, "POST", "/api/sounds/delete", {"bank": "greetings", "file": "a.wav"})[0] == 200
    assert not (folder / "a.wav").exists() and not (folder / "a.mouth.json").exists() and (folder / "b.wav").exists()
    assert [f[0] for f in audio.banks["greetings"].files] == ["b.wav"]
    assert call(server, "POST", "/api/sounds/delete", {"bank": "greetings", "file": "a.wav"})[0] == 404
    assert call(server, "POST", "/api/sounds/delete", {"bank": "greetings", "file": "../x.wav"})[0] == 404


@pytest.mark.parametrize("name", ["../evil.wav", "a/b.wav", "notes.txt", ".hidden.wav", "x" * 200 + ".wav", ""])
def test_bad_upload_names_are_refused(server, audio, tmp_path, name):
    import urllib.parse
    status, _, _ = call(server, "PUT", f"/api/sounds/upload?bank=greetings&file={urllib.parse.quote(name)}", raw=b"x")
    assert status == 400
    assert not list((tmp_path / "sounds").rglob("*evil*"))


def test_upload_to_unknown_bank_and_empty_body(server, audio):
    assert call(server, "PUT", "/api/sounds/upload?bank=nope&file=a.wav", raw=b"x")[0] == 404
    assert call(server, "PUT", "/api/sounds/upload?bank=greetings&file=a.wav", raw=b"")[0] == 400


def test_mouth_track_validation(server, audio, tmp_path):
    assert call(server, "PUT", "/api/mouth?bank=greetings&file=nope.wav", {"levels": [0.1]})[0] == 404


# ---------------------------------------------------------------------------------------------- backups

@pytest.fixture
def loc(machine, tmp_path, monkeypatch):
    import backup
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr("pathlib.Path.home", classmethod(lambda cls: home))
    sounds = tmp_path / "s"
    sounds.mkdir()
    (sounds / "a.wav").write_bytes(b"x")
    location = backup.Locations(config=machine["path"], sounds=sounds, plugins=tmp_path / "p",
                                data=tmp_path / "d", backups=tmp_path / "auto")
    monkeypatch.setattr(backup.Locations, "current", classmethod(lambda cls: location))
    monkeypatch.setattr("backup._config_problems", lambda path: [])
    monkeypatch.setattr("backup.auto_settings", lambda: (True, 5, True))
    return location


def test_backup_download_and_restore_upload(server, machine, loc):
    made = call(server, "POST", "/api/backups", {"sounds": True})[1]
    listing = call(server, "GET", "/api/backups")[1]["backups"]
    assert [b["name"] for b in listing] == [made["name"]]
    status, archive, _ = call(server, "GET", f"/api/backups/download?kind=saved&name={made['name']}")
    assert status == 200 and archive[:2] == b"PK"
    machine["path"].write_text("config_version: 2\nchanged: true\n")
    staged = call(server, "POST", "/api/restore/upload", raw=archive)[1]
    assert {p["part"] for p in staged["parts"]} >= {"config", "sounds"}
    result = call(server, "POST", "/api/restore/apply", {"token": staged["token"], "only": ["config"]})
    assert result[0] == 200 and "changed" not in machine["path"].read_text() and machine["reloads"] == 1
    assert list((loc.backups).glob("auto-restore-*.zip"))
    assert call(server, "POST", "/api/restore/apply", {"token": staged["token"]})[0] == 404     # used once


def test_bad_backup_uploads_and_names(server, loc, tmp_path):
    assert call(server, "POST", "/api/restore/upload", raw=b"not a zip")[0] == 400
    assert call(server, "GET", "/api/backups/download?kind=saved&name=..%2Fx.zip")[0] == 404
    assert call(server, "GET", "/api/backups/download?kind=other&name=a.zip")[0] == 404
    junk = tmp_path / "x.zip"
    with zipfile.ZipFile(junk, "w") as z:
        z.writestr("hello.txt", "hi")
    assert call(server, "POST", "/api/restore/upload", raw=junk.read_bytes())[0] == 400


# ---------------------------------------------------------------------------------------------- updates

def test_update_runs_in_its_own_unit(server, machine, loc, monkeypatch, tmp_path):
    import update
    script = tmp_path / "setup.sh"
    script.write_text("#!/bin/bash\n")
    commands = []

    class Done:
        returncode, stderr = 0, ""
    monkeypatch.setattr(update, "INSTALLED_SETUP", str(script))
    monkeypatch.setattr(update, "fetch_releases", lambda: [{"tag": "v1.2.0", "prerelease": False, "date": "", "has_deb": True}])
    monkeypatch.setattr("web.maintenance.subprocess.run", lambda command, **kw: commands.append(command) or Done())
    assert call(server, "POST", "/api/update", {"version": "1.2.0"})[0] == 200
    installs = [c for c in commands if c[0] == "sudo"]
    assert len(installs) == 1 and "GOBLIN_VERSION=v1.2.0" in installs[0] and installs[0][:3] == ["sudo", "-n", "systemd-run"]
    assert call(server, "POST", "/api/update", {"version": "v9.9.9"})[0] == 400
    assert call(server, "POST", "/api/update", {"version": "x; reboot"})[0] == 400
    assert len([c for c in commands if c[0] == "sudo"]) == 1


def test_update_without_passwordless_sudo_says_so(server, loc, monkeypatch, tmp_path):
    import update
    script = tmp_path / "setup.sh"
    script.write_text("x")

    class Refused:
        returncode, stderr = 1, "sudo: a password is required"
    monkeypatch.setattr(update, "INSTALLED_SETUP", str(script))
    monkeypatch.setattr("web.maintenance.subprocess.run", lambda command, **kw: Refused())
    status, data, _ = call(server, "POST", "/api/update", {})
    assert status == 501 and "without a password" in data["error"]


# ---------------------------------------------------------------------------------------------- misc

def test_web_settings_defaults():
    set_web({})
    settings = WebSettings()
    assert settings.enabled is True and settings.auth == "none" and settings.bind == "0.0.0.0" and settings.port == 8080


def test_web_config_checks():
    from config_check import check_data, errors_in, warnings_in
    base = {"config_version": 1}
    assert not [f for f in check_data({**base, "web": {"enabled": True, "auth": "none", "port": 8080}}) if f.path.startswith("web")]
    assert any(f.path == "web.auth" for f in errors_in(check_data({**base, "web": {"auth": "token"}})))
    assert any(f.path == "web.port" for f in errors_in(check_data({**base, "web": {"port": 99999}})))
    assert any(f.path == "web.enabled" for f in errors_in(check_data({**base, "web": {"enabled": "yes"}})))
    assert any(f.path == "web.auth" for f in warnings_in(check_data({**base, "web": {"auth": "password"}})))
    assert any(f.path == "web.prot" for f in warnings_in(check_data({**base, "web": {"prot": 1}})))


def test_start_web_off_and_password_needed(monkeypatch):
    from web import start_web
    set_web({"enabled": False})
    assert start_web(lambda: None, lambda old: None) is None
    set_web({"auth": "password"})
    with pytest.raises(RuntimeError, match="web-password"):
        start_web(lambda: None, lambda old: None)


def test_port_in_use_is_reported(machine):
    first = start(machine)
    try:
        set_web({"bind": "127.0.0.1", "port": first.port})
        from web import start_web
        with pytest.raises(RuntimeError, match="cannot listen"):
            start_web(lambda: machine["player"], lambda old: None)
    finally:
        first.stop()


def test_web_password_command(tmp_path, monkeypatch):
    import main
    from typer.testing import CliRunner
    path = tmp_path / "c.yml"
    path.write_text("config_version: 2\n")
    monkeypatch.setattr(config, "CONFIG_PATH", path)
    result = CliRunner().invoke(main.app, ["web-password"], input="longenough1\nlongenough1\n")
    assert result.exit_code == 0, result.output
    from config_file import ConfigFile
    stored = ConfigFile(path).values("web")["password_hash"]
    assert auth.check_password("longenough1", stored) and "longenough1" not in path.read_text()
    short = CliRunner().invoke(main.app, ["web-password"], input="abc\nabc\n")
    assert short.exit_code == 1


# ---------------------------------------------------------------------------------------------- review fixes

def test_plugins_are_not_restored_from_the_page_without_a_password(server, machine, loc):
    (loc.plugins / "dispenser").mkdir(parents=True)
    (loc.plugins / "dispenser" / "mine.py").write_text("x = 1\n")
    made = call(server, "POST", "/api/backups", {})[1]
    _, archive, _ = call(server, "GET", f"/api/backups/download?kind=saved&name={made['name']}")
    staged = call(server, "POST", "/api/restore/upload", raw=archive)[1]
    assert staged["allow_plugins"] is False
    status, data, _ = call(server, "POST", "/api/restore/apply", {"token": staged["token"]})      # all parts
    assert status == 403 and "password" in data["error"]
    staged = call(server, "POST", "/api/restore/upload", raw=archive)[1]
    assert call(server, "POST", "/api/restore/apply", {"token": staged["token"], "only": ["config"]})[0] == 200


def test_plugins_are_restored_when_a_password_is_set(machine, loc):
    server = start(machine, auth="password", password_hash=auth.hash_password("longenough"))
    try:
        _, _, response = call(server, "POST", "/api/login", {"password": "longenough"})
        session = {"Cookie": response.getheader("Set-Cookie").split(";")[0]}
        (loc.plugins / "dispenser").mkdir(parents=True)
        (loc.plugins / "dispenser" / "mine.py").write_text("x = 1\n")
        made = call(server, "POST", "/api/backups", {}, headers=session)[1]
        _, archive, _ = call(server, "GET", f"/api/backups/download?kind=saved&name={made['name']}", headers=session)
        staged = call(server, "POST", "/api/restore/upload", raw=archive, headers=session)[1]
        assert staged["allow_plugins"] is True
        assert call(server, "POST", "/api/restore/apply", {"token": staged["token"]}, headers=session)[0] == 200
    finally:
        server.stop()


def test_only_the_newest_upload_is_kept_and_old_ones_expire(server, machine, loc, monkeypatch):
    made = call(server, "POST", "/api/backups", {})[1]
    _, archive, _ = call(server, "GET", f"/api/backups/download?kind=saved&name={made['name']}")
    first = call(server, "POST", "/api/restore/upload", raw=archive)[1]["token"]
    second = call(server, "POST", "/api/restore/upload", raw=archive)[1]["token"]
    assert call(server, "POST", "/api/restore/apply", {"token": first, "only": ["config"]})[0] == 404
    import web.maintenance as maintenance
    monkeypatch.setattr(maintenance, "PENDING_SECONDS", -1)
    assert call(server, "POST", "/api/restore/apply", {"token": second, "only": ["config"]})[0] == 404


def test_a_second_change_while_one_is_applying_is_refused(server, machine):
    entered, release = threading.Event(), threading.Event()
    original = machine["controller"]._reload

    def slow(backup, shutil):
        entered.set()
        release.wait(5)
        return original(backup, shutil)
    machine["controller"]._reload = slow
    first = threading.Thread(target=lambda: call(server, "PUT", "/api/config/component/thing", {"values": {"speed": 6}}))
    first.start()
    assert entered.wait(5)
    status, data, _ = call(server, "PUT", "/api/config/component/thing", {"values": {"speed": 7}})
    release.set()
    first.join()
    assert status == 409 and "Another change" in data["error"]


def test_negative_content_length_is_refused(server):
    conn = http.client.HTTPConnection("127.0.0.1", server.port, timeout=5)
    conn.request("POST", "/api/mark", body="", headers={"X-Goblin": "1", "Content-Length": "-5"})
    assert conn.getresponse().status == 400


def test_session_reveals_nothing_before_login(machine):
    server = start(machine, auth="password", password_hash=auth.hash_password("longenough"))
    try:
        info = call(server, "GET", "/api/session")[1]
        assert info["logged_in"] is False and "host" not in info and "addresses" not in info
    finally:
        server.stop()


def test_a_bad_versions_log_does_not_break_the_releases_page(server, loc, monkeypatch):
    import update
    update.versions_log_path().parent.mkdir(parents=True, exist_ok=True)
    update.versions_log_path().write_text("2026-10-01T00:00:00Z unknown\n2026-11-01T00:00:00Z 1.1.0\n")
    monkeypatch.setattr(update, "fetch_releases", lambda: [])
    monkeypatch.setattr(update, "installed_version", lambda: "v1.2.0")
    status, data, _ = call(server, "GET", "/api/update/releases")
    assert status == 200 and data["previous"] == "v1.1.0"


def test_a_running_update_is_not_started_twice(server, loc, monkeypatch, tmp_path):
    import update
    script = tmp_path / "setup.sh"
    script.write_text("x")

    class Active:
        returncode, stdout, stderr = 0, "active\n", ""
    monkeypatch.setattr(update, "INSTALLED_SETUP", str(script))
    monkeypatch.setattr("web.maintenance.subprocess.run", lambda command, **kw: Active())
    status, data, _ = call(server, "POST", "/api/update", {})
    assert status == 409 and "already running" in data["error"]


def test_editing_the_raw_config_after_another_change_is_refused(server, machine):
    first = call(server, "GET", "/api/config/text")[1]
    machine["path"].write_text(first["text"] + "# edited by hand meanwhile\n")
    status, data, _ = call(server, "PUT", "/api/config/text",
                           {"text": "config_version: 2\nsequences: {}\n", "stamp": first["stamp"]})
    assert status == 409 and "changed by someone else" in data["error"]
    assert "edited by hand" in machine["path"].read_text()


def test_display_names(server, machine):
    from web.controller import tidy_name
    assert tidy_name("card_dispenser") == "Card Dispenser" and tidy_name("gs_body") == "Gs Body" and tidy_name("LED_strip") == "LED Strip"
    titles = {e["name"]: e["title"] for e in call(server, "GET", "/api/state")[1]["entries"]}
    assert titles == {"Sequences": "Sequences", "thing": "Thing"}
    rows = {r["key"]: r for r in call(server, "GET", "/api/config/component/thing")[1]["settings"]}
    assert rows["display_name"]["default"] == "Thing" and not rows["display_name"]["set"]
    assert call(server, "PUT", "/api/config/component/thing", {"values": {"display_name": "Left Thing"}})[0] == 200
    assert "display_name: Left Thing" in machine["path"].read_text()
    import yaml
    config.Config._instance._config = {**yaml.safe_load(machine["path"].read_text()), "web": {}}    # what a reload does
    assert {e["name"]: e["title"] for e in call(server, "GET", "/api/state")[1]["entries"]}["thing"] == "Left Thing"
    call(server, "PUT", "/api/config/component/thing", {"values": {"display_name": "  "}})
    assert "display_name" not in machine["path"].read_text()


def test_display_name_passes_the_config_check():
    from config_check import check_data
    dispenser = {"type": "dispenser", "class": "two_motor_card"}
    findings = check_data({"config_version": 1, "components": {"d": {**dispenser, "display_name": "Left"}}})
    assert not [f for f in findings if "display_name" in f.path]
    assert any("display_name" in f.path for f in check_data({"config_version": 1, "components": {"d": {**dispenser, "display_name": 5}}}))


# ---------------------------------------------------------------------------------------------- bank management

BANK_CONFIG = """config_version: 2
audio_player:
  sounds_dir: SOUNDS
  sound_banks:
    greetings: {mode: random}   # hello
    fortunes: {mode: sequential}
components:
  thing:
    speed: 5
sequences:
  greet:
    sounds: [fortunes, greetings]
    blocks:
      - {sound: greetings/hello}
"""


@pytest.fixture
def banks(machine, audio, tmp_path):
    machine["path"].write_text(BANK_CONFIG.replace("SOUNDS", str(tmp_path / "sounds")))
    (tmp_path / "sounds" / "greetings").mkdir(parents=True, exist_ok=True)
    (tmp_path / "sounds" / "greetings" / "hello.wav").write_bytes(b"x")
    return tmp_path / "sounds"


def test_create_bank(server, machine, banks):
    assert call(server, "POST", "/api/sounds/bank", {"name": "goodbyes", "mode": "random"})[0] == 200
    text = machine["path"].read_text()
    assert "goodbyes" in text and "# hello" in text and machine["reloads"] == 1
    assert call(server, "POST", "/api/sounds/bank", {"name": "GOODBYES"})[0] == 409
    assert call(server, "POST", "/api/sounds/bank", {"name": "../x"})[0] == 400
    assert call(server, "POST", "/api/sounds/bank", {"name": "ok", "mode": "loud"})[0] == 400
    assert machine["reloads"] == 1


def test_rename_bank_moves_folder_and_updates_sequences(server, machine, banks):
    assert call(server, "POST", "/api/sounds/bank/rename", {"name": "greetings", "new_name": "hellos"})[0] == 200
    text = machine["path"].read_text()
    assert "hellos" in text and "greetings" not in text
    assert text.index("hellos") < text.index("fortunes")            # keeps its place
    assert "sound: hellos/hello" in text and "[fortunes, hellos]" in text
    assert (banks / "hellos" / "hello.wav").exists() and not (banks / "greetings").exists()


def test_rename_bank_refusals_and_failed_reload_put_things_back(server, machine, banks):
    assert call(server, "POST", "/api/sounds/bank/rename", {"name": "greetings", "new_name": "fortunes"})[0] == 409
    (banks / "taken").mkdir()
    assert call(server, "POST", "/api/sounds/bank/rename", {"name": "greetings", "new_name": "taken"})[0] == 409
    assert call(server, "POST", "/api/sounds/bank/rename", {"name": "nope", "new_name": "x"})[0] == 404
    before = machine["path"].read_text()
    machine["fail"] = True
    assert call(server, "POST", "/api/sounds/bank/rename", {"name": "greetings", "new_name": "hellos"})[0] == 400
    assert (banks / "greetings" / "hello.wav").exists() and not (banks / "hellos").exists()
    assert machine["path"].read_text() == before


def test_remove_bank(server, machine, banks):
    status, body, _ = call(server, "POST", "/api/sounds/bank/delete", {"name": "greetings"})
    assert status == 409 and "greet" in body["error"]               # a sequence still plays it
    assert call(server, "POST", "/api/sounds/bank/delete", {"name": "nope"})[0] == 404
    machine["path"].write_text(BANK_CONFIG.replace("SOUNDS", str(banks)).split("sequences:")[0])
    assert call(server, "POST", "/api/sounds/bank/delete", {"name": "greetings"})[0] == 200
    assert "greetings" not in machine["path"].read_text() and "fortunes" in machine["path"].read_text()
    assert (banks / "greetings" / "hello.wav").exists()             # the sounds stay unless asked for


def test_remove_bank_and_its_sounds(server, machine, banks):
    machine["path"].write_text(BANK_CONFIG.replace("SOUNDS", str(banks)).split("sequences:")[0])
    assert call(server, "POST", "/api/sounds/bank/delete", {"name": "greetings", "delete_files": True})[0] == 200
    assert not (banks / "greetings").exists()


# ---------------------------------------------------------------------------------------------- the sound player is not a component

def test_the_sound_player_is_its_own_entry_with_its_own_settings(server, machine, audio, tmp_path):
    audio.config_fields = lambda: [("sounds_dir", "~/sounds", "Folder of banks"), ("mouth_tracks", True, "Make tracks")]
    machine["controller"]._entries_for = None
    entries = {e["name"]: e for e in call(server, "GET", "/api/state")[1]["entries"]}
    assert entries["sounds"]["title"] == "Sounds" and "audio" not in entries
    data = call(server, "GET", "/api/config/component/sounds")[1]
    assert data["prefix"] == "audio_player" and [r["key"] for r in data["settings"]] == ["sounds_dir", "mouth_tracks"]
    assert call(server, "PUT", "/api/config/component/sounds", {"values": {"display_name": "Mine"}})[0] == 400
    assert call(server, "PUT", "/api/config/component/sounds", {"values": {"mouth_tracks": False}})[0] == 200
    assert "mouth_tracks: false" in machine["path"].read_text()


# ---------------------------------------------------------------------------------------------- setup: components, activators, sequences

SETUP_CONFIG = """# my machine
config_version: 3
audio_player:
  sound_banks: {greet: {mode: random}, fortune: {mode: sequential}}
components:
  dealer: {type: dispenser, class: two_motor_card}   # the card dealer
  body: {type: animatronic, class: gs_body}
activators:
  coin: {type: gpiozero_button, sequence: fortune, trigger_pin: 21}
sequences:
  fortune:
    sounds: [greet, fortune]
    blocks:
      - {component: body, action: lip_sync, until: fortune}
      - {component: dealer, action: dispense, with: fortune}
  hello:
    sounds: [greet]
"""


@pytest.fixture
def setup(server, machine, tmp_path):
    (tmp_path / "s").mkdir(exist_ok=True)
    machine["path"].write_text(SETUP_CONFIG.replace("audio_player:", f"audio_player:\n  sounds_dir: {tmp_path / 's'}"))
    return server


def test_the_catalog_describes_classes_settings_and_actions(setup):
    kinds = call(setup, "GET", "/api/catalog")[1]["kinds"]
    dealer = next(c for c in kinds["dispenser"] if c["class"] == "two_motor_card")
    assert dealer["plugin"] is False
    assert any(f["key"] == "pick_pins" and f["pin"] for f in dealer["fields"])
    dispense = next(a for a in dealer["actions"] if a["name"] == "dispense")
    assert dispense["args"] == [{"name": "count", "type": "int", "required": False, "default": 1}] and dispense["doc"]
    body = next(c for c in kinds["animatronic"] if c["class"] == "gs_body")
    lip_sync = next(a for a in body["actions"] if a["name"] == "lip_sync")
    assert [a["name"] for a in lip_sync["args"]] == ["audio_data", "duration"] and lip_sync["doc"]
    assert "animate" not in [a["name"] for a in body["actions"]]
    assert not {"test", "status", "shutdown", "config_fields"} & {a["name"] for a in dealer["actions"]}
    assert body["lanes"] == [{"name": "Mouth", "actions": ["lip_sync"]}, {"name": "Arm", "actions": ["move_arm", "reset_arm"]}]
    assert dealer["lanes"] == []
    est = call(setup, "GET", "/api/setup")[1]["components"]
    dealer_est = next(c for c in est if c["class"] == "two_motor_card")["estimates"]["dispense"]
    assert 3 < dealer_est[0] < dealer_est[1] < 12 and dealer_est[2]["repeat"] == "count"
    assert next(c for c in est if c["class"] == "gs_body")["estimates"]["reset_arm"][0] == 0
    assert any(c["class"] == "gpiozero_button" for c in kinds["activator"])


def test_the_overview_lists_the_setup_and_what_uses_each_component(setup):
    data = call(setup, "GET", "/api/setup")[1]
    assert [c["name"] for c in data["components"]] == ["dealer", "body"]
    assert data["components"][0]["used_by"] == ["fortune"] and data["components"][0]["title"] == "Dealer"
    assert data["activators"][0]["sequence"] == "fortune" and set(data["sequences"]) == {"fortune", "hello"}
    assert data["banks"] == ["fortune", "greet"] and data["stamp"]


def test_add_a_component_keeps_comments_and_refuses_what_would_break_the_config(setup, machine):
    ok = call(setup, "POST", "/api/components", {"name": "body2", "kind": "animatronic", "class": "gs_body",
                                                "settings": {"arm_pin": 4, "mouth_pin": 5}})
    assert ok[0] == 200 and machine["reloads"] == 1
    text = machine["path"].read_text()
    assert "# the card dealer" in text and "# my machine" in text and "body2" in text
    config.Config._instance = None
    # the same pins as the first dealer: a problem the check finds, so nothing is saved
    clash = call(setup, "POST", "/api/components", {"name": "dealer2", "kind": "dispenser", "class": "two_motor_card"})
    assert clash[0] == 400 and "GPIO" in clash[1]["error"] and clash[1]["findings"]
    assert "dealer2" not in machine["path"].read_text() and machine["reloads"] == 1


@pytest.mark.parametrize("body, status", [
    ({"name": "dealer", "kind": "dispenser", "class": "two_motor_card"}, 409),
    ({"name": "1bad", "kind": "dispenser", "class": "two_motor_card"}, 400),
    ({"name": "audio", "kind": "dispenser", "class": "two_motor_card"}, 400),
    ({"name": "x", "kind": "activator", "class": "gpiozero_button"}, 400),
    ({"name": "x", "kind": "dispenser", "class": "nope"}, 400),
])
def test_bad_components_are_refused(setup, machine, body, status):
    assert call(setup, "POST", "/api/components", body)[0] == status
    assert machine["reloads"] == 0


def test_remove_and_rename_a_component(setup, machine):
    status, body, _ = call(setup, "POST", "/api/components/delete", {"name": "dealer"})
    assert status == 409 and "fortune" in body["error"]
    assert call(setup, "POST", "/api/components/rename", {"name": "dealer", "new_name": "body"})[0] == 409
    assert call(setup, "POST", "/api/components/rename", {"name": "dealer", "new_name": "card_dealer"})[0] == 200
    text = machine["path"].read_text()
    assert "card_dealer" in text and "component: card_dealer" in text and "component: dealer" not in text
    assert text.index("card_dealer") < text.index("body:")                  # keeps its place
    config.Config._instance = None
    machine["path"].write_text(machine["path"].read_text().replace("component: card_dealer, action: dispense, with: fortune", "component: body, action: move_arm, args: {duration: 1}"))
    assert call(setup, "POST", "/api/components/delete", {"name": "card_dealer"})[0] == 200
    assert "card_dealer" not in machine["path"].read_text()
    assert call(setup, "POST", "/api/components/delete", {"name": "nope"})[0] == 404


def test_activators(setup, machine):
    assert call(setup, "POST", "/api/activators", {"name": "lever", "class": "gpiozero_button", "sequence": "hello",
                                                  "settings": {"trigger_pin": 20}})[0] == 200
    assert "lever" in machine["path"].read_text()
    assert call(setup, "POST", "/api/activators", {"name": "lever2", "class": "gpiozero_button", "sequence": "nope",
                                                  "settings": {"trigger_pin": 19}})[0] == 400      # no such sequence
    assert call(setup, "POST", "/api/activators", {"name": "lever3", "class": "gpiozero_button", "sequence": "hello",
                                                  "settings": {"trigger_pin": 21}})[0] == 400      # pin 21 is the coin's
    assert call(setup, "PUT", "/api/activators/coin", {"sequence": "hello", "values": {"trigger_pin": 26}, "reset": []})[0] == 200
    text = machine["path"].read_text()
    assert "sequence: hello" in text and "trigger_pin: 26" in text
    assert call(setup, "POST", "/api/activators/delete", {"name": "coin"})[0] == 200
    assert call(setup, "POST", "/api/activators/delete", {"name": "coin"})[0] == 404


def test_checking_a_sequence_names_every_bad_block(setup):
    sequence = {"sounds": ["greet", "nope"],
                "blocks": [{"component": "ghost", "action": "dispense"},
                           {"component": "body", "action": "lip_sync", "args": {"audio_dat": 1}},
                           {"component": "dealer", "action": "dispense", "after": "zzz"},
                           {"component": "dealer", "action": "dispense", "with": "greet"}]}
    found = call(setup, "POST", "/api/sequences/check", {"sequence": sequence})[1]["findings"]
    by_block = {f["block"]: f["text"] for f in found}
    assert "no sound bank 'nope'" in by_block["sounds"] and "unknown component" in by_block["1"]
    assert "audio_dat" in by_block["2"] and "'zzz'" in by_block["3"]
    assert "4" not in by_block
    good = {"sounds": ["greet"], "blocks": [{"component": "body", "action": "lip_sync", "until": "sounds"}]}
    assert call(setup, "POST", "/api/sequences/check", {"sequence": good})[1]["findings"] == []
    assert call(setup, "POST", "/api/sequences/check", {"sequence": "no"})[0] == 400


def test_saving_creating_renaming_and_deleting_sequences(setup, machine):
    sequence = {"sounds": ["greet"], "blocks": [{"component": "dealer", "action": "dispense", "args": {"count": 2}}]}
    assert call(setup, "POST", "/api/sequences", {"name": "extra one", "sequence": sequence})[0] == 200
    assert call(setup, "POST", "/api/sequences", {"name": "extra one", "sequence": sequence})[0] == 409
    assert call(setup, "POST", "/api/sequences", {"name": "bad/name", "sequence": sequence})[0] == 400
    text = machine["path"].read_text()
    assert "extra one" in text and "# the card dealer" in text
    bad = call(setup, "PUT", "/api/sequences/extra%20one", {"sequence": {"blocks": [{"component": "ghost", "action": "x"}]}})
    assert bad[0] == 400 and "ghost" in bad[1]["error"]
    assert call(setup, "PUT", "/api/sequences/extra%20one", {"sequence": {"sounds": ["fortune"]}})[0] == 200
    assert call(setup, "PUT", "/api/sequences/missing", {"sequence": {}})[0] == 404
    assert call(setup, "POST", "/api/sequences/rename", {"name": "fortune", "new_name": "hello"})[0] == 409
    assert call(setup, "POST", "/api/sequences/rename", {"name": "fortune", "new_name": "tell"})[0] == 200
    assert "sequence: tell" in machine["path"].read_text()                  # the coin follows it
    status, body, _ = call(setup, "POST", "/api/sequences/delete", {"name": "tell"})
    assert status == 409 and "coin" in body["error"]
    assert call(setup, "POST", "/api/sequences/delete", {"name": "hello"})[0] == 200


def test_a_stale_sequence_save_is_refused(setup, machine):
    stamp = call(setup, "GET", "/api/setup")[1]["stamp"]
    machine["path"].write_text(machine["path"].read_text() + "\n# edited by hand\n")
    body = {"sequence": {"sounds": ["greet"]}, "stamp": stamp}
    assert call(setup, "PUT", "/api/sequences/hello", body)[0] == 409


def test_trying_a_sequence_runs_it_and_checks_first(setup, machine):
    assert call(setup, "POST", "/api/sequences/run", {"sequence": {}})[0] == 400
    assert call(setup, "POST", "/api/sequences/run", {"sequence": {"blocks": [{"bad": 1}]}})[0] == 400
    assert call(setup, "POST", "/api/sequences/run", {"sequence": {"sounds": ["greet"]}})[0] == 200
    deadline = time.time() + 3
    while not [p for p in machine["player"].played if p[0] == "draft"] and time.time() < deadline:
        time.sleep(0.02)
    assert ("draft", {"sounds": ["greet"]}) in machine["player"].played
    call(setup, "POST", "/api/stop")
    assert machine["player"].stopped_current is True


def test_a_sequence_to_yaml_and_back(setup):
    sequence = {"sounds": ["greet", "fortune"], "blocks": [{"sound": "greet", "after": "sounds"}]}
    text = call(setup, "POST", "/api/sequences/to_yaml", {"sequence": sequence})[1]["text"]
    assert "sounds: [greet, fortune]" in text

    def load(text):
        return call(setup, "POST", "/api/sequences/from_yaml", {"text": text})
    assert load(text)[1]["sequence"] == sequence
    assert load("mine:\n  sounds: [greet]\n")[1]["sequence"] == {"sounds": ["greet"]}
    assert load("mine:\n  - sound: greet\n")[0] == 400
    assert load("a: [unclosed")[0] == 400
    assert load("just text")[0] == 400


def test_yaml_with_odd_values_is_refused_not_a_crash(setup):
    def load(text):
        return call(setup, "POST", "/api/sequences/from_yaml", {"text": text})
    assert load("- null\n")[0] == 400
    assert load("blocks: [{component: x, action: y, wait: 2024-01-01}]\n")[0] == 400
    assert load("blocks: [5]\n")[0] == 400
    assert load("blocks: &a [{args: *a}]\n")[0] == 400

