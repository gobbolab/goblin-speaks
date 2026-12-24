import sys
import threading
import time
import types

import pytest

sys.modules.setdefault("pygame", types.ModuleType("pygame"))

from audio.audio_player import AudioPlayer, PlayedSequence
from audio.envelope import MouthTrack
from config import Config
from sequence.player import SequencePlayer


class Recorder:
    """A component whose actions record when they ran and take a little while."""

    def __init__(self):
        self.began, self.log, self.heard = time.monotonic(), [], []

    def _act(self, name, seconds, fail=False):
        self.log.append((name, round(time.monotonic() - self.began, 1)))
        time.sleep(seconds)
        if fail:
            raise RuntimeError(f"{name} broke")

    # a lane each, so that different actions of the fake may run at the same time
    LANES = {name: [name] for name in ("animate", "dispense", "fail", "quick", "needs", "anything", "talk")}

    def animate(self, duration=0): self._act("animate", duration)
    def dispense(self): self._act("dispense", 0.2)
    def fail(self): self._act("fail", 0.1, fail=True)
    def quick(self): self._act("quick", 0)
    def needs(self, thing, extra=1): self._act("needs", 0)
    def anything(self, **kwargs): self._act("anything", 0)

    def talk(self, audio_data=None, duration=None):
        self.heard.append(audio_data)
        self._act("talk", float(audio_data if audio_data is not None else duration))


LENGTHS = {"intro": 0.3, "pre": 0.3, "fortune": 0.4, "post": 0.3, "ding": 0.2}


class FakeAudio:
    def __init__(self):
        self.calls = []

    def play(self, bank, file_name=None, block=False):
        self.calls.append(("play", bank, file_name))
        return PlayedSequence(LENGTHS[bank], {bank: 0.0})

    def play_sequence(self, sounds, block=False):
        self.calls.append(("sequence", list(sounds)))
        at, starts, spans = 0.0, {}, []
        for ref in sounds:
            bank = ref.split("/")[0]
            starts.setdefault(bank, at)
            spans.append((bank, at, at + LENGTHS[bank]))
            at += LENGTHS[bank]
        mouth = MouthTrack(round(i * 0.01, 2) for i in range(round(at / 0.05)))
        return PlayedSequence(at, starts, mouth, spans)


def make_player(sequence, audio=None):
    import config
    config.Config._instance = object.__new__(config.Config)
    config.Config._instance._config = {"sequences": {"s": sequence}}
    try:
        part = Recorder()
        player = SequencePlayer({"c": part}, audio=audio or FakeAudio())
        part.began = time.monotonic()
        return player, part
    finally:
        config.Config._instance = None


def block(action, **extra):
    return {"component": "c", "action": action, **extra}


def timed(sounds=(), blocks=()):
    return {"sounds": list(sounds), "blocks": list(blocks)}


def played(sequence, audio=None):
    player, part = make_player(sequence, audio)
    part.began = time.monotonic()
    player.play("s")
    return dict(part.log), part, player


def test_blocks_start_together_and_the_sequence_waits_for_all():
    started = time.monotonic()
    times, _, _ = played(timed(blocks=[block("animate", args={"duration": 0.6}), block("dispense")]))
    assert times["animate"] == times["dispense"] == 0.0
    assert time.monotonic() - started == pytest.approx(0.6, abs=0.15)


def test_a_block_can_wait_seconds_a_sound_all_the_sounds_or_other_blocks():
    times, _, _ = played(timed(["pre", "post"], [
        block("quick", wait=0.1),
        block("dispense", **{"with": "post", "wait": 0.1}),                  # post starts at 0.3
        block("needs", args={"thing": 1}, after="sounds"),                   # 0.6
        block("animate", args={"duration": 0.4}, after="pre", name="a"),     # 0.3 to 0.7
        block("anything", after=["a", "pre"]),
    ]))
    assert times["quick"] == pytest.approx(0.1, abs=0.1)
    assert times["dispense"] == pytest.approx(0.4, abs=0.1)
    assert times["needs"] == pytest.approx(0.6, abs=0.1)
    assert times["animate"] == pytest.approx(0.3, abs=0.1)
    assert times["anything"] == pytest.approx(0.7, abs=0.15)


def test_until_gives_the_action_just_that_stretch_of_the_sounds():
    times, part, _ = played(timed(["intro", "pre", "fortune", "post"], [block("talk", until="fortune", **{"with": "pre"})]))
    heard = part.heard[0]
    assert times["talk"] == pytest.approx(0.3, abs=0.1)
    assert heard == pytest.approx(0.7, abs=0.02) and heard.starts == pytest.approx({"pre": 0.0, "fortune": 0.3}, abs=1e-6)
    assert [bank for bank, _, _ in heard.spans] == ["pre", "fortune"]
    assert heard.mouth[0] == 0.06 and len(heard.mouth) == 14 and heard.mouth.step == 0.05


def test_until_all_the_sounds_from_a_number_of_seconds():
    _, part, _ = played(timed(["pre", "post"], [block("talk", until="sounds", wait=0.2)]))
    assert part.heard[0] == pytest.approx(0.4, abs=0.02) and part.heard[0].starts == pytest.approx({"post": 0.1})


def test_until_a_sound_that_is_already_over_does_nothing(capsys):
    times, _, _ = played(timed(["pre", "post"], [block("talk", until="pre", wait=0.5)]))
    assert "talk" not in times and "already over" in capsys.readouterr().out


def body_blocks(blocks, sounds=("pre", "fortune", "post"), lengths=lambda ref: None):
    class Body:
        LANES = {"Mouth": ["lip_sync"], "Arm": ["move_arm", "reset_arm"]}
        def lip_sync(self, audio_data=None, duration=None): pass
        def move_arm(self, audio_data=None, duration=None): pass
        def reset_arm(self): pass

    Config._instance = object.__new__(Config)
    Config._instance._config = {"sequences": {}}
    try:
        player = SequencePlayer(components={"c": Body()}, audio=FakeAudio())
        return player.problems(timed(list(sounds), blocks), lengths)
    finally:
        Config._instance = None


SHORT = {"duration": 1}


@pytest.mark.parametrize("blocks", [
    [block("lip_sync", until="sounds"), block("move_arm", until="sounds")],                  # different lanes
    [block("move_arm", args=SHORT), block("move_arm", args=SHORT, wait=1)],                  # back to back
    [block("move_arm", until="pre"), block("move_arm", until="post", **{"with": "fortune"})],
    [block("move_arm", until="post", name="a"), block("reset_arm", after="a")],
    [block("reset_arm", name="r"), block("move_arm", args=SHORT, after="r")],
    [{"sound": "ding", "after": "sounds", "name": "b"}, {"sound": "ding", "after": "b"}],
])
def test_blocks_that_cannot_overlap_are_fine(blocks):
    assert body_blocks(blocks) == []


@pytest.mark.parametrize("blocks, where", [
    ([block("move_arm", until="sounds"), block("move_arm", args=SHORT)], "2"),
    ([block("move_arm", args={"duration": 2}), block("reset_arm", wait=1)], "2"),
    ([block("reset_arm"), block("move_arm", args=SHORT, wait=30)], "2"),                     # how long a reset takes is not known
    ([block("move_arm", until="pre"), block("move_arm", args=SHORT, **{"with": "pre"})], "2"),
    ([block("lip_sync", args=SHORT, after="fortune"), block("lip_sync", args=SHORT, wait=60)], "2"),   # sounds can be any length
    ([{"sound": "ding", "wait": 1}], "1"),                                                   # over the sounds
    ([{"sound": "ding", "after": "sounds"}, {"sound": "ding", "after": "sounds"}], "2"),
])
def test_blocks_that_could_overlap_in_a_lane_are_refused(blocks, where):
    [(found, message)] = body_blocks(blocks)
    assert found == where and "could overlap" in message


# (shortest, longest) seconds: all of pre, fortune and post are over by 10.0 at the latest, 7.0 at the earliest
BOUNDS = {"pre": (2.0, 3.0), "fortune": (4.0, 5.0), "post": (1.0, 2.0), "ding": (0.5, 0.5)}.get


@pytest.mark.parametrize("blocks, fine", [
    ([block("move_arm", until="sounds"), block("move_arm", args=SHORT, wait=10)], True),
    ([block("move_arm", until="sounds"), block("move_arm", args=SHORT, wait=9.9)], False),
    ([block("move_arm", args={"duration": 2}), block("move_arm", args=SHORT, **{"with": "fortune"})], True),   # pre is 2 s or more
    ([block("move_arm", args={"duration": 2.5}), block("move_arm", args=SHORT, **{"with": "fortune"})], False),
    ([block("reset_arm"), block("move_arm", args=SHORT, wait=30)], False),       # how long a reset takes is still unknown
    ([{"sound": "ding", "wait": 10}], True),
    ([{"sound": "ding", "wait": 10}, {"sound": "ding", "wait": 10.5}], True),
])
def test_known_sound_lengths_show_what_cannot_overlap(blocks, fine):
    assert (body_blocks(blocks, lengths=BOUNDS) == []) == fine


def test_the_message_says_when_the_lane_is_free():
    [(_, message)] = body_blocks([block("move_arm", until="sounds"), block("move_arm", args=SHORT, wait=1)], lengths=BOUNDS)
    assert "can run until 10.0 s" in message


def test_a_block_waits_for_its_lane_when_sounds_have_grown(capsys):
    class Arm(Recorder):
        LANES = {"Arm": ["animate", "quick"]}

    part = Arm()
    Config._instance = object.__new__(Config)
    Config._instance._config = {"sequences": {"s": timed(blocks=[block("animate", args={"duration": 0.4}),
                                                                block("quick", wait=0.1)])}}
    try:
        player = SequencePlayer(components={"c": part}, audio=FakeAudio())
    finally:
        Config._instance = None
    part.began = time.monotonic()
    player.play("s")
    assert dict(part.log)["quick"] == pytest.approx(0.4, abs=0.1)
    assert "waits" in capsys.readouterr().out


def test_until_a_sound_that_ends_before_the_start_is_refused():
    [(where, message)] = body_blocks([block("move_arm", until="pre", **{"with": "fortune"})])
    assert where == "1" and "is over before" in message


def test_a_sound_block_lasts_as_long_as_its_sound():
    audio = FakeAudio()
    times, _, _ = played(timed(blocks=[{"sound": "ding/a", "wait": 0.1, "name": "bell"}, block("quick", after="bell")]), audio)
    assert times["quick"] == pytest.approx(0.3, abs=0.1) and audio.calls == [("play", "ding", "a")]


def test_a_sequence_lasts_until_its_sounds_are_over():
    started = time.monotonic()
    played(timed(["fortune"]))
    assert time.monotonic() - started == pytest.approx(0.4, abs=0.15)


def test_a_failing_block_stops_what_is_after_it_and_nothing_else(capsys):
    player, part = make_player(timed(blocks=[block("fail", name="f"), block("animate", args={"duration": 0.3}),
                                             block("quick", after="f"), block("dispense", wait=0.2)]))
    with pytest.raises(RuntimeError, match="fail broke"):
        player.play("s")
    assert {name for name, _ in part.log} == {"fail", "animate", "dispense"}
    assert "Block 1 failed" in capsys.readouterr().out
    assert player._running is None          # the sequence can be triggered again


@pytest.mark.parametrize("sequence, message", [
    (5, "has 'sounds'"),
    ([{"sound": "pre"}], "not a list of steps"),
    ({"steps": []}, "not 'steps'"),
    (timed(blocks=["quick"]), "Block 1: a block must be a map"),
    (timed(blocks=[block("quick"), block("nope")]), "Block 2: component 'c' has no action 'nope'"),
    (timed(blocks=[{"component": "c"}]), "needs an 'action'"),
    (timed(blocks=[block("_act")]), "no action '_act'"),
    (timed(blocks=[block("quick", args=[1])]), "'args' must be a map"),
    (timed(blocks=[block("quick", delay=1)]), "not 'delay'"),
    (timed(blocks=[block("animate", args={"durration": 1})]), "c.animate has no argument 'durration'. It takes: duration"),
    (timed(blocks=[block("needs")]), "c.needs needs 'thing' in its args"),
    (timed(blocks=[block("animate", args={"duration": {"inner": ["$x"]}})]), r"no \$results"),
    (timed(blocks=[block("talk")]), "needs to know how long"),
    (timed(blocks=[block("quick", wait="soon")]), "'wait' must be a number"),
    (timed(blocks=[block("quick", wait=-1)]), "'wait' must be a number"),
    (timed(["pre"], [block("quick", **{"with": "post"})]), "'post' is not one"),
    (timed(["pre"], [block("quick", after="nothing")]), "'nothing' is none of them"),
    (timed(["pre"], [block("quick", after="pre", **{"with": "pre"})]), "not both"),
    (timed(["pre"], [block("talk", until="post")]), "'until' names a sound"),
    (timed(blocks=[block("talk", until="sounds")]), "'until' names a sound"),
    (timed(["pre"], [block("talk", until=["pre"])]), "'until' names a sound"),
    (timed(["pre"], [block("talk", during=["pre"])]), "not 'during'"),
    (timed(["pre"], [block("quick", until="pre")]), "so it has no 'until'"),
    (timed(["pre"], [block("talk", until="pre", args={"duration": 1})]), "takes no audio_data or duration"),
    (timed(["pre"], [{"sound": "ding", "action": "play"}]), "not 'action'"),
    (timed(blocks=[{"sound": ""}]), "'sound' must be a sound bank"),
    (timed([5]), "The sounds: 'sounds' is a list"),
    (timed(["pre"], [block("quick", name="pre")]), "cannot be a block's name"),
    (timed(blocks=[block("quick", name="a"), block("quick", name="a")]), "two blocks are named 'a'"),
    (timed(blocks=[block("quick", name="a", after="b"), block("quick", name="b", after="a")]), "after this one"),
    (timed(blocks=[block("quick", name="a", after="a")]), "after this one"),
    (timed(blocks=[{"component": "audio", "action": "play"}]), "no longer a component.*sound: <bank>"),
])
def test_what_is_wrong_is_explained_before_anything_runs(sequence, message):
    audio = FakeAudio()
    player, part = make_player(sequence, audio)
    with pytest.raises(ValueError, match=message):
        player.play("s")
    assert part.log == [] and audio.calls == []


def test_every_bad_block_is_named():
    player, _ = make_player(timed())
    found = player.problems(timed(blocks=[block("nope"), block("quick"), block("needs")]))
    assert [where for where, _ in found] == ["1", "3"]


def test_sounds_without_an_audio_player_say_so():
    player, _ = make_player(timed(["pre"]))
    player.audio = None
    with pytest.raises(ValueError, match="no audio player"):
        player.play("s")


def test_play_sequence_reports_where_each_sound_starts():
    class Sound:
        def __init__(self, length): self.length = length
        def get_length(self): return self.length
        def play(self): pass

    class Bank:
        def __init__(self, length): self.sound = Sound(length)
        def get_sound(self): return self.sound
        def mouth_levels(self, sound): return None

    player = object.__new__(AudioPlayer)
    player._stopped = threading.Event()
    player._banks = {"pre": Bank(1.5), "fortune": Bank(4.0), "post": Bank(2.0)}
    played = player.play_sequence(["pre", "missing", "fortune", "post"])
    assert played == pytest.approx(7.5)
    assert played.starts == {"pre": 0.0, "fortune": 1.5, "post": 5.5}
    assert played.ends == {"pre": 1.5, "fortune": 5.5, "post": 7.5}
    assert isinstance(played, float)


def test_right_argument_names_and_a_catch_all_pass():
    _, part, _ = played(timed(blocks=[block("needs", args={"thing": 1}, name="n"),
                                      block("anything", args={"whatever": 2}, after="n")]))
    assert [name for name, _ in part.log] == ["needs", "anything"]


def test_shutdown_ends_a_running_sequence(capsys):
    player, part = make_player(timed(blocks=[block("animate", args={"duration": 0.3}), block("dispense", wait=5),
                                             block("quick", wait=6)]))
    runner = threading.Thread(target=player.play, args=("s",))
    runner.start()
    time.sleep(0.1)
    began = time.monotonic()
    player.shutdown()
    runner.join()
    assert time.monotonic() - began < 1.0              # it did not sit out the waits
    assert [name for name, _ in part.log] == ["animate"]
    assert "stopped early" in capsys.readouterr().out
    player.play("s")                                   # a stopped player starts nothing
    assert [name for name, _ in part.log] == ["animate"]


# ---------------------------------------------------------------------------------------------- stopping and trying

def test_stop_current_ends_a_sequence_that_is_waiting_at_once_and_it_is_logged_as_stopped():
    class Plays:
        def __init__(self):
            self.events = []
        def start(self, name, source): self.events.append("start"); return 1
        def finish(self, play_id, status): self.events.append(status)
        def ignored(self, name, source): pass
    player, part = make_player(timed(blocks=[block("dispense", wait=30, name="d"), block("quick", after="d")]))
    player.plays = Plays()
    thread = threading.Thread(target=player.play, args=("s",))
    thread.start()
    time.sleep(0.3)
    player.stop_current()
    thread.join(5)
    assert not thread.is_alive()
    assert part.log == [] and player.plays.events == ["start", "stopped"]


def test_run_draft_checks_then_runs_without_counting_a_play():
    player, part = make_player(timed())
    player.plays = type("P", (), {"start": lambda *a: 1 / 0})()        # would blow up if it were used
    assert player.run_draft(timed(blocks=[block("quick"), block("dispense")])) == "finished"
    assert {name for name, _ in part.log} == {"quick", "dispense"}
    with pytest.raises(ValueError, match="no action 'nope'"):
        player.run_draft(timed(blocks=[block("quick"), block("nope")]))
    assert len(part.log) == 2                       # nothing ran from the bad one


def test_run_draft_waits_for_a_sequence_that_is_playing_and_can_be_stopped():
    player, part = make_player(timed(blocks=[block("animate", args={"duration": 1.0})]))
    thread = threading.Thread(target=player.play, args=("s",))
    thread.start()
    time.sleep(0.2)
    with pytest.raises(ValueError, match="is playing"):
        player.run_draft(timed(blocks=[block("quick")]))
    thread.join(10)
    result = []
    runner = threading.Thread(target=lambda: result.append(player.run_draft(timed(blocks=[block("dispense", wait=30)]))))
    runner.start()
    time.sleep(0.3)
    player.stop_current()
    runner.join(5)
    assert result == ["stopped"]
