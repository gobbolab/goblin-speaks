import sys
import threading
import time
import types

import pytest

sys.modules.setdefault("pygame", types.ModuleType("pygame"))

from audio import audio_player
from audio.audio_player import AudioPlayer


class Sound:
    def __init__(self, seconds, log):
        self.seconds, self.log = seconds, log

    def get_length(self):
        return self.seconds

    def play(self):
        self.log.append(time.monotonic())


class Bank:
    def __init__(self, sound):
        self.sound = sound

    def get_sound(self):
        return self.sound

    def mouth_levels(self, sound):
        return None


@pytest.fixture
def player(monkeypatch):
    stopped = []
    monkeypatch.setattr(audio_player.pygame, "mixer", types.SimpleNamespace(stop=lambda: stopped.append(True)),
                        raising=False)
    log = []
    p = object.__new__(AudioPlayer)
    p._banks = {"a": Bank(Sound(0.2, log)), "b": Bank(Sound(0.2, log))}
    p._stopped = threading.Event()
    p.log, p.mixer_stops = log, stopped
    return p


def test_sounds_start_at_their_planned_seconds(player):
    began = time.monotonic()
    result = player.play_sequence(["a", "b", "a"], block=True)
    assert float(result) == pytest.approx(0.6)
    offsets = [t - began for t in player.log]
    assert offsets == pytest.approx([0.0, 0.2, 0.4], abs=0.1)


def test_stop_silences_the_mixer_and_ends_the_sequence(player):
    player.play_sequence(["a", "b", "a"])
    time.sleep(0.1)
    player.stop()
    time.sleep(0.4)
    assert len(player.log) == 1                 # the later sounds never started
    assert player.mixer_stops == [True]


def test_a_new_sequence_after_a_stop_plays_normally(player):
    player.stop()
    player.play_sequence(["a", "b"], block=True)
    assert len(player.log) == 2


def test_a_plain_play_does_not_cancel_a_stop_a_sequence_is_waiting_on(player):
    player.stop()                       # the flag is set, as when a sequence has just been stopped
    player.play("a")                    # not blocking: must leave it alone
    assert player._stopped.is_set()
