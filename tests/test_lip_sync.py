import threading
import json
import math
import os
import sys
import time
import types
from array import array

import pytest

sys.modules.setdefault("pygame", types.ModuleType("pygame"))

from animatronic import gs_body
from audio import envelope
from audio.audio_player import AudioPlayer, PlayedSequence


def tone(seconds, amplitude, rate=1000):
    """Signed 16-bit samples of a square wave, as pygame's get_raw would give."""
    return array('h', [amplitude if i % 2 else -amplitude for i in range(int(seconds * rate))]).tobytes()


def test_levels_follow_loudness_and_shut_in_quiet_parts():
    raw = tone(0.2, 10000) + tone(0.1, 800) + tone(0.2, 10000)     # loud, hushed, loud
    levels = envelope.levels_from_samples(raw, rate=1000)
    assert len(levels) == 10
    assert levels[:4] == [1.0] * 4
    assert levels[4:6] == [0.0, 0.0]            # 800/10000 is under the 15% gate
    assert levels[6:] == [1.0] * 4
    assert isinstance(levels, envelope.MouthTrack)


def test_a_loud_clip_and_a_quiet_clip_both_reach_fully_open():
    assert max(envelope.levels_from_samples(tone(0.5, 30000), 1000)) == 1.0
    assert max(envelope.levels_from_samples(tone(0.5, 300), 1000)) == 1.0


def test_silence_and_empty_sounds_give_a_shut_mouth():
    assert set(envelope.levels_from_samples(bytes(2000), 1000)) == {0.0}
    assert envelope.levels_from_samples(b"", 1000) == []


def test_stereo_is_mixed_to_mono():
    left = array('h', [4000, -4000] * 100)
    stereo = array('h')
    for sample in left:
        stereo.extend([sample, sample])
    assert envelope.levels_from_samples(stereo.tobytes(), 1000, channels=2) == \
        envelope.levels_from_samples(left.tobytes(), 1000, channels=1)


def test_percentile_matches_the_usual_definition():
    assert envelope._percentile([1, 2, 3, 4], 95) == pytest.approx(3.85)
    assert envelope._percentile([5], 95) == 5


def test_saved_levels_are_used_while_newer_than_the_sound_and_ignored_when_not(tmp_path):
    audio = tmp_path / "hello.mp3"
    audio.write_bytes(b"x")
    assert envelope.read_saved(str(audio)) is None
    (tmp_path / "hello.json").write_text(json.dumps([0, 0.5, 1.7]))          # an offline script's output
    assert envelope.read_saved(str(audio)) == [0, 0.5, 1.0]
    old = time.time() - 100
    os.utime(tmp_path / "hello.json", (old, old))
    assert envelope.read_saved(str(audio)) is None                           # the sound is newer
    (tmp_path / "hello.mouth.json").write_text("not json")
    assert envelope.read_saved(str(audio)) is None


def test_for_sound_works_it_out_once_then_reads_it_back(tmp_path):
    audio = tmp_path / "a.wav"
    audio.write_bytes(b"x")

    class Sound:
        calls = 0
        def get_raw(self):
            Sound.calls += 1
            return tone(0.2, 5000)
    first = envelope.for_sound(str(audio), Sound(), (1000, -16, 1))
    assert first == [1.0] * 4 and (tmp_path / "a.mouth.json").exists()
    assert envelope.for_sound(str(audio), Sound(), (1000, -16, 1)) == first
    assert Sound.calls == 1
    assert envelope.for_sound(str(tmp_path / "b.wav"), Sound(), (1000, 32, 1)) is None   # not 16-bit
    assert envelope.for_sound(str(tmp_path / "b.wav"), Sound(), None) is None


def test_tracks_for_several_sounds_are_laid_end_to_end():
    track = envelope.lay_out([(0.0, [1.0, 1.0]), (0.1, None), (0.3, [0.5, 0.5])], total=0.5)
    assert track[:2] == [1.0, 1.0] and track[2:6] == [0.0] * 4 and track[6:8] == [0.5, 0.5]
    assert len(track) == 10
    assert envelope.lay_out([(0.0, None)], 1.0) is None


def test_play_sequence_and_play_return_the_mouth_track():
    class Sound:
        def __init__(self, length): self.length = length
        def get_length(self): return self.length
        def play(self): pass

    class Bank:
        def __init__(self, length, levels):
            self.sound, self.levels = Sound(length), levels
        def get_sound(self): return self.sound
        def get_sound_by_name(self, name): return self.sound
        def mouth_levels(self, sound): return self.levels

    player = object.__new__(AudioPlayer)
    player._stopped = threading.Event()
    player._banks = {"pre": Bank(0.1, [1.0, 1.0]), "post": Bank(0.2, [0.5] * 4), "mute": Bank(1.0, None)}
    played = player.play_sequence(["pre", "post"])
    assert played.mouth == [1.0, 1.0, 0.5, 0.5, 0.5, 0.5]
    assert played.spans == [("pre", 0.0, pytest.approx(0.1)), ("post", pytest.approx(0.1), pytest.approx(0.3))]
    assert player.play_sequence(["mute"]).mouth is None
    single = player.play("post")
    assert single == pytest.approx(0.2) and single.mouth == [0.5] * 4 and single.starts == {"post": 0.0}


class Servo:
    def __init__(self): self.moves = []
    def set_pulse_width_range(self, low, high): pass
    @property
    def angle(self): return self.moves[-1][1] if self.moves else None
    @angle.setter
    def angle(self, value): self.moves.append((time.monotonic(), value))


@pytest.fixture
def body(monkeypatch):
    servos = {i: Servo() for i in range(16)}
    monkeypatch.setattr(gs_body, "ServoKit", lambda channels: types.SimpleNamespace(servo=servos))
    from config import Config
    Config._instance = object.__new__(Config)
    Config._instance._config = {"components": {"x": {"mouth_closed_angle": 0, "mouth_open_angle": 100}}}
    monkeypatch.setattr(gs_body.GSBody, "_animate_arm", lambda self, d: None)
    try:
        yield gs_body.GSBody(config_prefix="components.x")
    finally:
        Config._instance = None


def test_the_mouth_follows_the_track_and_ends_shut(body):
    track = envelope.MouthTrack([0.0, 1.0, 0.5, 0.5, 0.0])
    began = time.monotonic()
    body.lip_sync(PlayedSequence(0.25, {}, track))
    angles = [angle for _, angle in body.mouth.moves]
    assert angles == [0.0, 100.0, 50.0, 0.0]        # repeats are not sent again, and it ends shut
    flip = [t for t, a in body.mouth.moves if a == 100.0][0] - began
    assert flip == pytest.approx(0.05, abs=0.04)        # the second level, 0.05 s in


def test_the_sync_offset_delays_the_mouth(body):
    body.mouth_sync_offset = 0.15
    began = time.monotonic()
    body.lip_sync(PlayedSequence(0.4, {}, envelope.MouthTrack([1.0, 1.0, 1.0])))
    first = body.mouth.moves[0][0] - began
    assert first == pytest.approx(0.15, abs=0.05)


def test_the_mouth_stops_when_the_duration_ends(body):
    body.lip_sync(PlayedSequence(0.1, {}, envelope.MouthTrack([1.0] * 40)))      # a 2 s track, 0.1 s of audio
    assert body.mouth.moves[-1][1] == 0
    assert body.mouth.moves[-1][0] - body.mouth.moves[0][0] < 0.4


def test_plain_seconds_still_flap(body, monkeypatch):
    flapped = []
    monkeypatch.setattr(gs_body.GSBody, "_animate_mouth", lambda self, d: flapped.append(d))
    body.lip_sync(2.0)
    body.lip_sync(PlayedSequence(3.0, {}, None))         # audio without a track flaps too
    assert flapped == [2.0, 3.0]
