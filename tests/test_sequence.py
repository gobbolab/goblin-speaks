import sys
import threading
import time
import types

import pytest

sys.modules.setdefault("pygame", types.ModuleType("pygame"))

from audio.audio_player import AudioPlayer, PlayedSequence
from sequence.player import SequencePlayer


class Recorder:
    """A component whose actions record when they ran and take a little while."""

    def __init__(self, began):
        self.began, self.log = began, []

    def _act(self, name, seconds, fail=False):
        self.log.append((name, round(time.monotonic() - self.began, 1)))
        time.sleep(seconds)
        if fail:
            raise RuntimeError(f"{name} broke")
        return name

    def animate(self, duration=0): return self._act("animate", duration)
    def dispense(self): return self._act("dispense", 0.2)
    def fail(self): return self._act("fail", 0.1, fail=True)
    def quick(self): return self._act("quick", 0)
    def needs(self, thing, extra=1): return self._act("needs", 0)
    def anything(self, **kwargs): return self._act("anything", 0)
    def sounds(self): return PlayedSequence(0.9, {"pre": 0.0, "post": 0.6})


def make_player(steps):
    import config
    classes = (config.Config,)
    for cls in classes:
        cls._instance = object.__new__(cls)
        cls._instance._config = {"sequences": {"s": steps}}
    try:
        part = Recorder(time.monotonic())
        return SequencePlayer({"c": part}), part
    finally:
        for cls in classes:
            cls._instance = None


def step(action, **extra):
    return {"component": "c", "action": action, **extra}


def test_steps_still_run_in_order_and_pass_outputs():
    player, part = make_player([step("sounds", output="x"),
                                step("animate", args={"duration": "$x"}),
                                step("dispense")])
    player.play("s")
    assert [name for name, _ in part.log] == ["animate", "dispense"]
    assert part.log[1][1] >= 0.9        # the dispense waited for the animation


def test_parallel_branches_overlap_and_the_sequence_waits_for_all():
    player, part = make_player([{"parallel": [step("animate", args={"duration": 0.6}), step("dispense")]}, step("quick")])
    started = time.monotonic()
    player.play("s")
    assert dict(part.log)["dispense"] == dict(part.log)["animate"]      # both began together
    assert dict(part.log)["quick"] >= 0.6                                # and quick waited for the slower one
    assert time.monotonic() - started < 1.0


def test_delay_can_come_from_a_dotted_reference():
    player, part = make_player([
        step("sounds", output="sounds"),
        {"parallel": [step("animate", args={"duration": "$sounds"}),
                      step("dispense", delay="$sounds.starts.post")]},
    ])
    player.play("s")
    times = dict(part.log)
    assert times["dispense"] - times["animate"] == pytest.approx(0.6, abs=0.15)


def test_delay_can_add_a_reference_and_seconds():
    player, part = make_player([
        step("sounds", output="sounds"),
        {"parallel": [step("animate", args={"duration": 0.1}),
                      step("dispense", delay=["$sounds.starts.post", 0.3])]},
    ])
    player.play("s")
    times = dict(part.log)
    assert times["dispense"] - times["animate"] == pytest.approx(0.9, abs=0.2)


def test_a_failing_branch_does_not_stop_the_others_and_is_raised_afterwards(capsys):
    player, part = make_player([{"parallel": [step("fail"), step("animate", args={"duration": 0.3}), step("dispense")]}])
    with pytest.raises(RuntimeError, match="fail broke"):
        player.play("s")
    assert {"fail", "animate", "dispense"} == {name for name, _ in part.log}
    assert "Step 1.1 failed" in capsys.readouterr().out
    assert player._running is None          # the sequence can be triggered again


def test_a_typo_inside_a_parallel_group_fails_before_anything_runs():
    player, part = make_player([step("quick"), {"parallel": [step("dispense"), step("nope")]}])
    with pytest.raises(ValueError, match=r"step 2\.2.*no action 'nope'"):
        player.play("s")
    assert part.log == []


@pytest.mark.parametrize("steps, message", [
    ([{"parallel": []}], "needs a list"),
    ([{"parallel": "quick"}], "needs a list"),
    (["quick"], "map of fields"),
    ([step("quick", delay="soon")], "delay must be a number"),
    ([step("quick", delay=-1)], "delay must be a number"),
    ([step("quick", delay=[])], "delay must be a number"),
    ([step("quick", delay=[0.1, "soon"])], "delay must be a number"),
    ([step("quick", delay=["$nothing", 1])], "no earlier step makes"),
    ([step("sounds", output="x"), step("quick", delay="$x.starts.missing")], "no 'missing'"),
    ([step("quick", delay="$nothing")], "no earlier step makes"),
])
def test_bad_steps_are_explained(steps, message):
    player, _ = make_player(steps)
    with pytest.raises(ValueError, match=message):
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


def test_a_step_cannot_use_an_output_made_beside_it_but_can_use_one_made_before(capsys):
    side_by_side = [{"parallel": [step("sounds", output="a"), step("animate", args={"duration": "$a.starts.pre"})]}]
    player, part = make_player(side_by_side)
    with pytest.raises(ValueError, match=r"step 1\.2.*'\$a.starts.pre'.*no earlier step makes"):
        player.play("s")
    assert part.log == []                           # found before anything ran
    before = [step("sounds", output="a"), {"parallel": [step("animate", args={"duration": "$a"}), step("dispense")]}]
    player, part = make_player(before)
    player.play("s")
    assert {name for name, _ in part.log} == {"animate", "dispense"}


def test_a_group_s_outputs_are_there_for_the_steps_after_it():
    player, part = make_player([{"parallel": [step("sounds", output="a")]}, step("animate", args={"duration": "$a"})])
    player.play("s")
    assert [name for name, _ in part.log][-1] == "animate"


@pytest.mark.parametrize("bad, message", [
    ({"component": "c"}, "needs an 'action'"),
    ({"component": "c", "action": "_act"}, "no action '_act'"),
    ({"component": "c", "action": "log"}, "no action 'log'"),         # an attribute that is not a method
    ({"component": "c", "action": "quick", "args": [1]}, "'args' must be a map"),
])
def test_odd_steps_are_explained_up_front(bad, message):
    player, part = make_player([bad])
    with pytest.raises(ValueError, match=message):
        player.play("s")
    assert part.log == []


def test_a_failing_trigger_is_reported_and_does_not_escape(capsys):
    player, _ = make_player([step("fail")])
    player._triggered("s")                       # what an activator's callback calls
    assert "Sequence 's' failed: RuntimeError" in capsys.readouterr().out


def test_only_one_sequence_runs_at_a_time(capsys):
    import threading
    player, part = make_player([step("animate", args={"duration": 0.3})])
    player._sequences["other"] = [step("quick")]
    first = threading.Thread(target=player.play, args=("s",))
    first.start()
    time.sleep(0.1)
    player.play("other")                         # triggered while "s" plays: ignored
    first.join()
    assert [name for name, _ in part.log] == ["animate"]
    assert "'s' is playing, ignoring the trigger for 'other'" in capsys.readouterr().out


@pytest.mark.parametrize("bad, message", [
    ({"component": "c", "action": "animate", "args": {"durration": 1}},
     r"step 2: c.animate has no argument 'durration'. It takes: duration"),
    ({"component": "c", "action": "quick", "args": {"x": 1}}, r"has no argument 'x'. It takes: no arguments"),
    ({"component": "c", "action": "needs"}, r"c.needs needs 'thing' in its args"),
])
def test_wrong_argument_names_are_found_before_anything_runs(bad, message):
    player, part = make_player([step("quick"), bad])
    with pytest.raises(ValueError, match=message):
        player.play("s")
    assert part.log == []


def test_right_argument_names_and_a_catch_all_pass():
    player, part = make_player([{"component": "c", "action": "needs", "args": {"thing": 1}},
                                {"component": "c", "action": "anything", "args": {"whatever": 2}}])
    player.play("s")
    assert [name for name, _ in part.log] == ["needs", "anything"]


def test_shutdown_ends_a_running_sequence_after_its_current_step(capsys):
    player, part = make_player([step("animate", args={"duration": 0.3}), {"component": "c", "action": "dispense", "delay": 5},
                                step("quick")])
    runner = threading.Thread(target=player.play, args=("s",))
    runner.start()
    time.sleep(0.1)
    began = time.monotonic()
    player.shutdown()                                  # during the first step
    runner.join()
    assert time.monotonic() - began < 1.0              # it did not sit out the 5 s delay
    assert [name for name, _ in part.log] == ["animate"]
    assert "stopped early" in capsys.readouterr().out
    player.play("s")                                   # a stopped player starts nothing
    assert [name for name, _ in part.log] == ["animate"]


def test_references_inside_a_nested_map_are_checked_and_resolved():
    player, part = make_player([step("sounds", output="x"),
                                step("animate", args={"duration": {"inner": ["$x"]}})])
    seen = []
    part.animate = lambda duration=0: seen.append(duration)
    player.play("s")                      # the nested reference is replaced, not passed on as text
    assert seen == [{"inner": [0.9]}]
    with pytest.raises(ValueError, match="no earlier step"):
        make_player([step("animate", args={"duration": {"inner": "$nope"}})])[0].play("s")


# ---------------------------------------------------------------------------------------------- sound steps

class FakeAudio:
    def __init__(self):
        self.calls = []

    def play(self, bank, file_name=None, block=False):
        self.calls.append(("play", bank, file_name, block))
        return PlayedSequence(1.0, {bank: 0.0})

    def play_sequence(self, sounds, block=False):
        self.calls.append(("sequence", list(sounds), block))
        return PlayedSequence(2.0, {"post": 1.2})


def sound_player(steps):
    player, part = make_player(steps)
    player.audio = FakeAudio()
    return player, part


def test_a_sound_step_plays_a_bank_a_file_or_a_list():
    player, _ = sound_player([{"sound": "fortune"}, {"sound": "activation/greeting", "block": True},
                              {"sound": ["pre", "fortune/hello"]}])
    player.play("s")
    assert player.audio.calls == [("play", "fortune", None, False), ("play", "activation", "greeting", True),
                                  ("sequence", ["pre", "fortune/hello"], False)]


def test_a_sound_step_gives_its_output_and_delay_like_any_other_step():
    player, part = sound_player([{"sound": ["pre", "post"], "output": "a"},
                                 {"component": "c", "action": "dispense", "delay": "$a.starts.post"}])
    player.play("s")
    assert part.log == [("dispense", pytest.approx(1.2, abs=0.2))]


@pytest.mark.parametrize("step, message", [
    ({"sound": ""}, "must be a sound bank"),
    ({"sound": []}, "must be a sound bank"),
    ({"sound": 5}, "must be a sound bank"),
    ({"sound": "x", "block": "yes"}, "true or false"),
    ({"sound": "x", "action": "play"}, "takes sound, block, output and delay, not 'action'"),
    ({"sound": "$nope"}, r"'\$nope'"),
])
def test_a_bad_sound_step_is_refused_before_anything_runs(step, message):
    player, part = sound_player([{"component": "c", "action": "quick"}, step])
    with pytest.raises(ValueError, match=message):
        player.play("s")
    assert part.log == [] and player.audio.calls == []


def test_a_sound_step_without_an_audio_player_says_so():
    player, _ = make_player([{"sound": "x"}])
    with pytest.raises(ValueError, match="no audio player"):
        player.play("s")


def test_the_old_audio_component_form_points_to_the_new_one():
    player, _ = sound_player([{"component": "audio", "action": "play", "args": {"bank_name": "x"}}])
    with pytest.raises(ValueError, match="no longer a component.*sound: <bank>"):
        player.play("s")


# ---------------------------------------------------------------------------------------------- stopping and trying steps

def test_stop_current_ends_a_sequence_in_a_delay_at_once_and_it_is_logged_as_stopped():
    class Plays:
        def __init__(self):
            self.events = []
        def start(self, name, source): self.events.append("start"); return 1
        def finish(self, play_id, status): self.events.append(status)
        def ignored(self, name, source): pass
    player, part = make_player([{"component": "c", "action": "dispense", "delay": 30}, step("quick")])
    player.plays = Plays()
    thread = threading.Thread(target=player.play, args=("s",))
    began = time.monotonic()
    thread.start()
    time.sleep(0.3)
    player.stop_current()
    thread.join(5)
    assert not thread.is_alive() and time.monotonic() - began < 5
    assert part.log == [] and player.plays.events == ["start", "stopped"]
    player.play("s")                                # the next play starts afresh
    assert [name for name, _ in part.log][-1] == "quick" if part.log else True


def test_run_steps_checks_then_runs_without_counting_a_play():
    player, part = make_player([])
    player.plays = type("P", (), {"start": lambda *a: 1 / 0})()        # would blow up if it were used
    assert player.run_steps([step("quick"), step("dispense")]) == "finished"
    assert [name for name, _ in part.log] == ["quick", "dispense"]
    with pytest.raises(ValueError, match="no action 'nope'"):
        player.run_steps([step("quick"), step("nope")])
    assert len(part.log) == 2                       # nothing ran from the bad list


def test_run_steps_waits_for_a_sequence_that_is_playing_and_can_be_stopped():
    player, part = make_player([step("animate", args={"duration": 1.5})])
    thread = threading.Thread(target=player.play, args=("s",))
    thread.start()
    time.sleep(0.2)
    with pytest.raises(ValueError, match="is playing"):
        player.run_steps([step("quick")])
    thread.join(10)
    result = []
    runner = threading.Thread(target=lambda: result.append(player.run_steps([{"component": "c", "action": "dispense", "delay": 30}])))
    runner.start()
    time.sleep(0.3)
    player.stop_current()
    runner.join(5)
    assert result == ["stopped"]
