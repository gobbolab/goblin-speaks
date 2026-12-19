import sys
import types

import pytest

sys.modules.setdefault("pygame", types.ModuleType("pygame"))

from animatronic import gs_body
from audio import envelope
from audio.audio_player import PlayedSequence


@pytest.fixture
def body(monkeypatch):
    class Kit:
        def __init__(self, channels):
            self.servo = {i: object() for i in range(16)}
    monkeypatch.setattr(gs_body, "ServoKit", Kit)
    from src.config import Config
    Config._instance = object.__new__(Config)
    Config._instance._config = {}
    ran = []
    monkeypatch.setattr(gs_body.GSBody, "_GSBody__animate_mouth", lambda self, d: ran.append(("mouth", d)))
    monkeypatch.setattr(gs_body.GSBody, "_GSBody__animate_arm", lambda self, d: ran.append(("arm", d)))
    try:
        instance = gs_body.GSBody(config_prefix="components.x")
        instance.ran = ran
        yield instance
    finally:
        Config._instance = None


@pytest.mark.parametrize("call", [
    lambda body: body.animate(PlayedSequence(4.5, {"pre": 0.0})),     # the audio result
    lambda body: body.animate(4.5),                                    # plain seconds
    lambda body: body.animate(audio_data=4.5),
    lambda body: body.animate(duration=4.5),                           # the old argument name
])
def test_animate_runs_for_the_length_of_the_audio(body, call):
    call(body)
    assert sorted(body.ran) == [("arm", 4.5), ("mouth", 4.5)]


def test_animate_needs_something_to_go_on(body):
    with pytest.raises(ValueError, match="audio_data"):
        body.animate()


# ----- the test screen's actions -----

import threading
import time

from test_actions import actions_for


class Servo:
    def __init__(self): self.angle = None; self.moves = []

    def __setattr__(self, name, value):
        if name == "angle":
            self.__dict__.setdefault("moves", []).append(value)
        object.__setattr__(self, name, value)


@pytest.fixture
def real_body(monkeypatch):
    servos = {i: Servo() for i in range(16)}
    monkeypatch.setattr(gs_body, "ServoKit", lambda channels: types.SimpleNamespace(servo=servos))
    from src.config import Config
    Config._instance = object.__new__(Config)
    Config._instance._config = {"components": {"x": {
        "arm_duration": 0.02, "arm_steps": 4, "mouth_movement_delay": 0.01, "arm_delay": 0,
        "mouth_closed_angle": 10, "mouth_open_angle": 90, "arm_start": 0, "arm_end": 20}}}
    try:
        yield gs_body.GSBody(config_prefix="components.x")
    finally:
        Config._instance = None


def test_the_body_offers_arm_mouth_and_full_tests(real_body):
    labels = [action.label for action in actions_for(real_body)]
    assert labels == ["Arm Sweep", "Arm Start", "Arm End", "Mouth Open", "Mouth Close", "Mouth Flap", "Arm and Mouth Test",
                      "I2C Check", "Set Mouth Angles", "Set Arm Angles"]
    assert [a.stoppable for a in actions_for(real_body)] == [False, False, False, False, False, True, False, False, False, False]
    assert [a.interactive for a in actions_for(real_body)] == [False] * 10
    mouth, arm = actions_for(real_body)[-2:]
    assert (mouth.servo, mouth.title, mouth.base_angle) == (real_body.mouth, "Mouth servo", 10)
    assert (mouth.channel, mouth.channel_key) == (1, "mouth_pin")
    assert [m[:3] for m in mouth.marks] == [("c", "closed", "mouth_closed_angle"), ("o", "open", "mouth_open_angle")]
    assert [m[3] for m in mouth.marks] == [10, 90]          # the config's current values
    assert (arm.servo, arm.title) == (real_body.arm, "Arm servo")
    assert (arm.channel, arm.channel_key) == (0, "arm_pin")
    assert [m[:3] for m in arm.marks] == [("s", "start", "arm_start"), ("e", "end", "arm_end")]


def test_arm_sweep_goes_out_and_back(real_body):
    next(a for a in actions_for(real_body) if a.label == "Arm Sweep").func()
    moves = real_body.arm.moves
    assert moves[0] == 0 and max(moves) == 20 and moves[-1] == 0


def test_mouth_flap_runs_until_stopped_and_ends_shut(real_body):
    stop = threading.Event()
    flap = next(a for a in actions_for(real_body) if a.label == "Mouth Flap")
    worker = threading.Thread(target=flap.func, args=(stop,))
    worker.start()
    time.sleep(0.1)
    stop.set()
    worker.join(2)
    assert not worker.is_alive()
    moves = real_body.mouth.moves
    assert 90 in moves and moves[-1] == 10


def test_mouth_open_and_close_go_to_the_configured_angles(real_body):
    by_label = {a.label: a for a in actions_for(real_body)}
    by_label["Mouth Open"].func()
    by_label["Mouth Close"].func()
    assert real_body.mouth.moves == [90, 10]


def test_arm_start_and_end_go_to_the_configured_angles(real_body):
    by_label = {a.label: a for a in actions_for(real_body)}
    by_label["Arm End"].func()
    by_label["Arm Start"].func()
    assert real_body.arm.moves == [20, 0]


def test_status_shows_the_servo_positions(real_body):
    assert "mouth (channel 1) at ?" in real_body.status()
    real_body.mouth.angle = 90
    assert "mouth (channel 1) at 90°" in real_body.status()
    assert "closed 10° open 90°" in real_body.status()


def test_lip_sync_is_one_entry_that_plays_the_chosen_sound(real_body):
    played = []

    class Audio:
        bank_names = ["pre_fortune", "empty"]
        def play(self, bank, file=None):
            played.append((bank, file))
            return PlayedSequence(0.0 if bank == "empty" else 0.1, {bank: 0.0},
                                  envelope.MouthTrack([1.0, 1.0]) if bank != "empty" else None)

    actions = actions_for(real_body, {"audio": Audio(), "goblin_body": real_body})
    assert actions[-1].label == "Lip-Sync" and len(actions) == 11
    actions[-1].play("pre_fortune", "hello.mp3")
    assert played == [("pre_fortune", "hello.mp3")]
    assert real_body.mouth.moves[0] == 90 and real_body.mouth.moves[-1] == 10
    actions[-1].play("empty", "x.mp3")                 # a sound with nothing to play does nothing
    assert len(real_body.mouth.moves) == 2
    assert [a.label for a in actions_for(real_body, {})] == [a.label for a in actions[:-1]]    # no audio, no entry


def test_i2c_check_prints_the_lines_and_reports_a_bus_that_cannot_be_read(real_body, monkeypatch, capsys):
    from animatronic import i2c_check
    monkeypatch.setattr(i2c_check, "check", lambda channels: [f"saw {channels}"])
    next(a for a in actions_for(real_body) if a.label == "I2C Check").func()
    assert "saw {'arm': 0, 'mouth': 1}" in capsys.readouterr().out

    def broken(channels):
        raise OSError("no such device")
    monkeypatch.setattr(i2c_check, "check", broken)
    next(a for a in actions_for(real_body) if a.label == "I2C Check").func()
    assert "Could not read the I2C bus: OSError: no such device" in capsys.readouterr().out
