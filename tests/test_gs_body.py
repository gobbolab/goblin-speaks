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
            self.servo = {i: Servo() for i in range(16)}
    monkeypatch.setattr(gs_body, "ServoKit", Kit)
    from config import Config
    Config._instance = object.__new__(Config)
    Config._instance._config = {}
    ran = []
    monkeypatch.setattr(gs_body.GSBody, "_animate_mouth", lambda self, d: ran.append(("mouth", d)))
    monkeypatch.setattr(gs_body.GSBody, "_animate_arm", lambda self, d: ran.append(("arm", d)))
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

    def set_pulse_width_range(self, low, high):
        self.pulse_range = (low, high)

    def __setattr__(self, name, value):
        if name == "angle":
            self.__dict__.setdefault("moves", []).append(value)
        object.__setattr__(self, name, value)


@pytest.fixture
def real_body(monkeypatch):
    servos = {i: Servo() for i in range(16)}
    monkeypatch.setattr(gs_body, "ServoKit", lambda channels: types.SimpleNamespace(servo=servos))
    from config import Config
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
    assert labels == ["Arm Sweep", "Arm Start", "Arm End", "Arm Reset", "Mouth Open", "Mouth Close", "Mouth Flap", "Arm and Mouth Test",
                      "I2C Check", "Set Mouth Angles", "Set Arm Angles"]
    assert [a.stoppable for a in actions_for(real_body)] == [False, False, False, False, False, False, True, False, False, False, False]
    assert [a.interactive for a in actions_for(real_body)] == [False] * 11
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

    actions = actions_for(real_body, {"goblin_body": real_body}, Audio())
    assert actions[-1].label == "Lip-Sync" and len(actions) == 12
    actions[-1].play("pre_fortune", "hello.mp3")
    assert played == [("pre_fortune", "hello.mp3")]
    assert real_body.mouth.moves[0] == 90 and real_body.mouth.moves[-1] == 10
    actions[-1].play("empty", "x.mp3")                 # a sound with nothing to play does nothing
    assert len(real_body.mouth.moves) == 2
    assert [a.label for a in actions_for(real_body, {}, None)] == [a.label for a in actions[:-1]]    # no audio, no entry


def test_i2c_check_prints_the_lines_and_reports_a_bus_that_cannot_be_read(real_body, monkeypatch, capsys):
    from animatronic import i2c_check
    monkeypatch.setattr(i2c_check, "check", lambda channels, ranges=None: [f"saw {channels} {ranges}"])
    next(a for a in actions_for(real_body) if a.label == "I2C Check").func()
    assert "saw {'arm': 0, 'mouth': 1} {'arm': (750, 2250), 'mouth': (750, 2250)}" in capsys.readouterr().out

    def broken(channels, ranges=None):
        raise OSError("no such device")
    monkeypatch.setattr(i2c_check, "check", broken)
    next(a for a in actions_for(real_body) if a.label == "I2C Check").func()
    assert "Could not read the I2C bus: OSError: no such device" in capsys.readouterr().out


def test_the_arm_stops_with_the_audio_and_rests_at_its_start(real_body):
    real_body.arm_duration, real_body.arm_steps, real_body.arm_delay = 0.4, 4, 0.4
    began = time.monotonic()
    real_body._animate_arm(0.3)                      # one sweep alone takes 0.4 s, and the pause 0.4 s more
    assert time.monotonic() - began < 0.5
    assert real_body.arm.moves[-1] == 0              # cut short mid-sweep, then back to the start


def test_the_mouth_flap_stops_on_time_and_ends_closed(real_body):
    real_body.mouth_movement_delay = 0.4
    began = time.monotonic()
    real_body._animate_mouth(0.1)
    assert time.monotonic() - began < 0.3
    assert real_body.mouth.moves[-1] == 10


def test_a_sweep_does_not_send_angles_a_servo_cannot_tell_apart(real_body):
    real_body.arm_steps, real_body.arm_duration = 200, 0.0
    real_body._smooth_servo_movement(real_body.arm, 0, 10, 0.0, 200)
    moves = real_body.arm.moves
    assert len(moves) <= 22 and moves[0] == 0 and moves[-1] == 10
    assert all(b - a >= 0.5 for a, b in zip(moves[:-2], moves[1:-1]))


def test_the_mouth_is_closed_when_something_goes_wrong_while_flapping(real_body):
    class Broken(Exception): pass
    original = type(real_body.mouth).__setattr__
    state = {"n": 0}

    def flaky(self, name, value):
        state["n"] += 1
        if name == "angle" and state["n"] == 2:
            raise Broken("i2c")
        original(self, name, value)
    type(real_body.mouth).__setattr__ = flaky
    try:
        with pytest.raises(Broken):
            real_body._animate_mouth(1.0)
    finally:
        type(real_body.mouth).__setattr__ = original
    assert real_body.mouth.moves[-1] == 10           # closed anyway


def test_shutdown_closes_the_mouth_then_releases_both_servos(real_body, monkeypatch):
    monkeypatch.setattr(gs_body.time, "sleep", lambda s: None)
    real_body.shutdown()
    assert real_body.mouth.moves == [10, None] and real_body.arm.moves == [None]


def test_each_servo_gets_its_pulse_range(monkeypatch):
    servos = {i: Servo() for i in range(16)}
    monkeypatch.setattr(gs_body, "ServoKit", lambda channels: types.SimpleNamespace(servo=servos))
    from config import Config
    Config._instance = object.__new__(Config)
    Config._instance._config = {"components": {"x": {"arm_min_pulse": 500, "arm_max_pulse": 2500}}}
    try:
        body = gs_body.GSBody(config_prefix="components.x")
    finally:
        Config._instance = None
    assert body.arm.pulse_range == (500, 2500) and body.mouth.pulse_range == (750, 2250)


@pytest.mark.parametrize("values, message", [
    ({"arm_steps": 0}, r"arm_steps: must be a whole number from 1 to 10000, got 0"),
    ({"arm_steps": 2.5}, r"arm_steps: must be a whole number"),
    ({"mouth_pin": 16}, r"mouth_pin: must be a whole number from 0 to 15"),
    ({"arm_end": 200}, r"arm_end: must be a number from 0 to 180, got 200"),
    ({"arm_min_pulse": 300}, r"arm_min_pulse: must be a number from 400 to 2600"),
    ({"arm_min_pulse": 2000, "arm_max_pulse": 1000}, r"arm_min_pulse must be less than arm_max_pulse"),
    ({"arm_pin": "zero"}, r"arm_pin: expected a number, got 'zero'"),
])
def test_odd_body_settings_are_refused_when_it_loads(monkeypatch, values, message):
    monkeypatch.setattr(gs_body, "ServoKit", lambda channels: types.SimpleNamespace(servo={i: Servo() for i in range(16)}))
    from config import Config
    Config._instance = object.__new__(Config)
    Config._instance._config = {"components": {"x": values}}
    try:
        with pytest.raises(ValueError, match=message):
            gs_body.GSBody(config_prefix="components.x")
    finally:
        Config._instance = None


# ----- lip-sync, move-arm and reset-arm as separate actions -----

def test_lip_sync_moves_only_the_mouth_and_closes_it(real_body):
    real_body.lip_sync(0.1)
    assert real_body.mouth.moves[-1] == 10 and len(real_body.mouth.moves) > 1
    assert real_body.arm.moves == [None] or real_body.arm.moves == []     # the arm was never told anything


def test_lip_sync_follows_the_audio_mouth_track(real_body):
    played = PlayedSequence(0.2, {"a": 0.0}, envelope.MouthTrack([1.0, 0.0, 1.0, 0.0]))
    real_body.lip_sync(played)
    assert 90 in real_body.mouth.moves and real_body.mouth.moves[-1] == 10


def test_move_arm_moves_only_the_arm_and_leaves_it_where_it_stopped(real_body):
    real_body.arm_duration, real_body.arm_steps, real_body.arm_delay = 0.4, 4, 0.4
    began = time.monotonic()
    real_body.move_arm(0.3)
    assert time.monotonic() - began < 0.5
    assert real_body.arm.moves[-1] not in (0, None)       # cut short mid-sweep, not snapped back
    assert real_body.mouth.moves == [None] or real_body.mouth.moves == []


def test_reset_arm_goes_back_to_its_start_from_part_way(real_body):
    real_body.arm.angle = 15
    real_body.arm.moves.clear()
    real_body.reset_arm()
    assert real_body.arm.moves[-1] == 0 and len(real_body.arm.moves) > 2     # smoothly, in steps
    assert real_body.arm.moves == sorted(real_body.arm.moves, reverse=True)


def test_reset_arm_when_already_home_or_released_just_sets_the_start(real_body):
    real_body.arm.angle = 0
    real_body.arm.moves.clear()
    real_body.reset_arm()
    assert real_body.arm.moves == [0]
    real_body.arm.angle = None
    real_body.arm.moves.clear()
    real_body.reset_arm()
    assert real_body.arm.moves == [0]


@pytest.mark.parametrize("name", ["lip_sync", "move_arm"])
def test_the_new_actions_need_something_to_go_on(real_body, name):
    with pytest.raises(ValueError, match="audio_data"):
        getattr(real_body, name)()


# ----- during: only while some banks play -----

def _played(real_body):
    track = envelope.MouthTrack([1.0] * 8)           # 0.4 s of an open mouth
    return PlayedSequence(0.4, {"a": 0.0, "b": 0.1, "c": 0.3}, track, [("a", 0.0, 0.1), ("b", 0.1, 0.3), ("c", 0.3, 0.4)])


def test_windows_merge_neighbours_and_skip_the_rest(real_body):
    played = _played(real_body)
    assert real_body._windows(played, ["a", "b"]) == [(0.0, 0.3)]
    assert real_body._windows(played, "c") == [(0.3, 0.4)]
    assert real_body._windows(played, ["a", "c"]) == [(0.0, 0.1), (0.3, 0.4)]
    assert real_body._windows(played, None) is None


def test_windows_refuse_what_cannot_be_known(real_body):
    with pytest.raises(ValueError, match="did not play"):
        real_body._windows(_played(real_body), "zzz")
    with pytest.raises(ValueError, match="result of a sound step"):
        real_body._windows(0.4, "a")


def test_lip_sync_during_keeps_the_mouth_shut_outside_the_banks(real_body):
    real_body.lip_sync(_played(real_body), during="b")
    opened = [m for m in real_body.mouth.moves if m == 90]
    assert opened and real_body.mouth.moves[-1] == 10
    first_open = real_body.mouth.moves.index(90)
    assert all(m in (10, 90, None) for m in real_body.mouth.moves[first_open:])


def test_move_arm_during_waits_for_its_bank_and_works_only_then(real_body):
    real_body.arm_duration, real_body.arm_steps, real_body.arm_delay = 0.05, 4, 0.0
    began = time.monotonic()
    real_body.move_arm(_played(real_body), during="c")      # plays 0.3 s to 0.4 s of the run
    took = time.monotonic() - began
    assert 0.3 <= took < 0.7 and real_body.arm.moves
