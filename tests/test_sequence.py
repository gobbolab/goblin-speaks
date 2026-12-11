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
    def sounds(self): return PlayedSequence(0.9, {"pre": 0.0, "post": 0.6})


def make_player(steps):
    import config
    from src import config as src_config      # the code imports the module under both names
    classes = (config.Config, src_config.Config)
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


def test_a_failing_branch_does_not_stop_the_others_and_is_raised_afterwards(capsys):
    player, part = make_player([{"parallel": [step("fail"), step("animate", args={"duration": 0.3}), step("dispense")]}])
    with pytest.raises(RuntimeError, match="fail broke"):
        player.play("s")
    assert {"fail", "animate", "dispense"} == {name for name, _ in part.log}
    assert "Step 1.1 failed" in capsys.readouterr().out
    assert "s" not in player._active        # the sequence can be triggered again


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
    ([step("sounds", output="x"), step("quick", delay="$x.starts.missing")], "no 'missing'"),
    ([step("quick", delay="$nothing")], "not been produced"),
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
    player._banks = {"pre": Bank(1.5), "fortune": Bank(4.0), "post": Bank(2.0)}
    played = player.play_sequence(["pre", "missing", "fortune", "post"])
    assert played == pytest.approx(7.5)
    assert played.starts == {"pre": 0.0, "fortune": 1.5, "post": 5.5}
    assert isinstance(played, float)
