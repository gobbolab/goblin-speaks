from contextlib import contextmanager

import pytest

from src.config import Config
from dispenser import DispenserFactory, TwoMotorCardDispenser
from dispenser import two_motor_card as module


class Clock:
    """Stands in for the time module so a deal runs instantly."""

    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += max(seconds, 1e-4)


def set_config(settings):
    Config._instance = object.__new__(Config)
    Config._instance._config = {"components": {"card_dispenser": settings}}


@pytest.fixture
def make(monkeypatch):
    monkeypatch.setattr(module, "time", Clock())
    made = []

    def _make(**settings):
        set_config(settings)
        dispenser = DispenserFactory.create("two_motor_card", config_prefix="components.card_dispenser")
        made.append(dispenser)
        return dispenser

    yield _make
    for dispenser in made:
        dispenser.shutdown()
    Config._instance = None


def feed_card(dispenser, length_mm, arrives_after_mm=10):
    """Fake beam: a card arrives after some pick travel and has the given measured length."""
    blocked_at = []

    def blocked():
        if not blocked_at:
            if dispenser.pick.mm_since(0) < arrives_after_mm:
                return False
            blocked_at.append(dispenser.exit.steps)
        return dispenser.exit.mm_since(blocked_at[0]) < length_mm + dispenser.length_offset

    dispenser._blocked = blocked


def coils(dispenser):
    return [pin.value for motor in (dispenser.pick, dispenser.exit) for pin in motor.pins]


def test_factory_builds_the_built_in(make):
    assert isinstance(make(), TwoMotorCardDispenser)


def test_steps_per_mm(make):
    d = make()
    assert d.pick.steps_per_mm == pytest.approx(2038 / (3.14159265 * 24), abs=0.01)
    assert d.exit.steps_per_mm == pytest.approx(2038 / 2 / (3.14159265 * 20), abs=0.01)
    d._jog([(d.pick, 10, 100)])
    d._jog([(d.exit, 10, 100)])
    assert (d.pick.steps, d.exit.steps) == (270, 162)


@pytest.mark.parametrize("direction, sign, expected_index", [(1, 1, 1), (-1, 1, 3), (1, -1, 3), (-1, -1, 1)])
def test_direction_sign(make, direction, sign, expected_index):
    d = make(pick_direction=direction)
    d.pick.start(sign)
    d.pick.run(module.time.monotonic())
    assert d.pick.index == expected_index
    assert tuple(int(p.value) for p in d.pick.pins) == d.pick.SEQUENCE[expected_index]


def test_beam_polarity(make):
    d = make()
    d.beam.pin.drive_low()      # phototransistor sees light
    assert not d._blocked()
    d.beam.pin.drive_high()     # card in the gap
    assert d._blocked()


@pytest.mark.parametrize("length, result", [(88.9, "dealt"), (100.0, "long read"), (70.0, "short read")])
def test_classification(make, length, result):
    d = make()
    feed_card(d, length)
    d.dispense()
    assert d.last_result == result
    assert not any(coils(d))


def test_no_card(make):
    d = make()
    d._blocked = lambda: False
    d.dispense()
    assert d.last_result == "no card"
    assert d.pick.mm_since(0) == pytest.approx(40, abs=0.2)
    assert not any(coils(d))


def test_jam_before_start_does_not_move(make):
    d = make()
    d._blocked = lambda: True
    d.dispense()
    assert d.last_result == "jam, beam already blocked"
    assert (d.pick.steps, d.exit.steps) == (0, 0)


def test_jam_while_dealing(make):
    d = make()
    feed_card(d, length_mm=1000)
    d.dispense()
    assert d.last_result == "jam"
    assert not any(coils(d))


@pytest.mark.parametrize("error", [RuntimeError, KeyboardInterrupt])
def test_coils_off_after_exception(make, error):
    d = make()
    reads = []

    def blocked():
        reads.append(1)
        if len(reads) > 50:
            raise error
        return False

    d._blocked = blocked
    with pytest.raises(error):
        d.dispense()
    assert d.pick.steps > 0
    assert not any(coils(d))


def test_bad_pin_list(make):
    with pytest.raises(ValueError, match="pick_pins"):
        make(pick_pins=[5, 6, 13])


def test_menu_moves_and_releases_coils(make, monkeypatch):
    d = make()
    answers = iter(["4", "", "5", "41", "2", "6", "9", "0"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    d._blocked = lambda: True
    d.test()
    # pick: 10 mm forward and back (4); exit move of 41 mm refused (5)
    assert d.pick.steps == 270 + 270
    assert d.exit.steps == 0
    assert d.last_result == "jam, beam already blocked"
    assert not any(coils(d))


def test_ctrl_c_in_menu_returns_to_menu(make, monkeypatch, capsys):
    d = make()
    answers = iter(["4", "10", "0"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))

    def interrupt():
        raise KeyboardInterrupt

    d._spin = interrupt
    d.test()
    assert "Stopped." in capsys.readouterr().out
    assert not any(coils(d))


def test_debug_timeline_order(make, capsys):
    d = make(debug=True)
    feed_card(d, 88.9)
    d.dispense()
    out = capsys.readouterr().out
    events = ["beam CLEAR", "exit motor start", "pick motor start", "beam BLOCKED",
              "pick motor stop", "card length", "eject 20 mm", "exit motor stop",
              "result: dealt", "coils released"]
    table = out[out.index("time s"):]
    positions = [table.index(event) for event in events]
    assert positions == sorted(positions)


def test_debug_off_by_default(make, capsys):
    d = make()
    feed_card(d, 88.9)
    d.dispense()
    assert "time s" not in capsys.readouterr().out


def test_debug_timeline_printed_when_interrupted(make, capsys):
    d = make(debug=True)

    def blocked():
        if d.pick.steps > 20:
            raise KeyboardInterrupt
        return False

    d._blocked = blocked
    with pytest.raises(KeyboardInterrupt):
        d.dispense()
    out = capsys.readouterr().out
    assert "interrupted by KeyboardInterrupt" in out
    assert not any(coils(d))


def test_menu_dispense_shows_timeline_then_restores_setting(make, monkeypatch, capsys):
    d = make()
    feed_card(d, 88.9)
    answers = iter(["6", "0"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    d.test()
    assert "time s" in capsys.readouterr().out
    assert d.debug is False


@pytest.mark.parametrize("end_with", [b"\n", b"\x1b"])
def test_run_until_stopped_ignores_beam(make, monkeypatch, capsys, end_with):
    d = make()
    # start, run for 50 polls, then stop with Enter (and leave with Esc) or Esc directly
    keys = iter([b"", b"\n"] + [b""] * 50 + [end_with, b"\x1b"])

    @contextmanager
    def fake_keys():
        yield lambda: next(keys)

    def no_beam():
        raise AssertionError("the beam must not be read")

    monkeypatch.setattr(module, "_single_keys", fake_keys)
    d._blocked = no_beam
    d._test_run()
    assert d.pick.steps > 0 and d.exit.steps > 0
    assert capsys.readouterr().out.count("Stopped after") == 1
    assert not any(coils(d))


def test_request_while_motors_are_in_use_is_ignored(make, capsys):
    import threading
    dispenser = make()
    done = []

    def other_thread():
        dispenser.dispense(1)
        done.append(True)

    with dispenser._in_use:
        thread = threading.Thread(target=other_thread)
        thread.start()
        thread.join(timeout=5)
    assert done == [True]
    assert "busy" in capsys.readouterr().out
    assert dispenser.last_result is None


def test_run_test_stops_when_input_closes(monkeypatch, make):
    import os
    dispenser = make()
    read, write = os.pipe()
    os.close(write)     # closed input reads as end of file
    import keys
    monkeypatch.setattr(keys.sys, "stdin", os.fdopen(read))
    monkeypatch.setattr(keys.termios, "tcgetattr", lambda fd: None)
    monkeypatch.setattr(keys.termios, "tcsetattr", lambda *args: None)
    monkeypatch.setattr(keys.tty, "setcbreak", lambda fd: None)
    with pytest.raises(EOFError):
        dispenser._test_run()


def test_screen_actions_run_without_prompts_and_release_coils(make, monkeypatch):
    dispenser = make()
    monkeypatch.setattr("builtins.input", lambda prompt="": pytest.fail("asked for input"))
    feed_card(dispenser, 88.9)
    import threading
    for action in dispenser.test_actions():
        stop = threading.Event()
        if action.stoppable:
            stop.set()      # stoppable ones run until told to stop
            action.func(stop)
        else:
            action.func()
        assert not any(coils(dispenser)), action.label


def test_run_until_stops_and_reports(make, capsys):
    import threading
    dispenser = make()
    stop = threading.Event()
    original = dispenser._spin
    count = []

    def spin():
        original()
        count.append(1)
        if len(count) == 200:
            stop.set()

    dispenser._spin = spin
    dispenser._run_until(stop)
    assert "Stopped after" in capsys.readouterr().out
    assert not any(coils(dispenser))
    assert dispenser.status().startswith("beam")


def test_two_motor_fields_match_what_the_class_uses(make):
    d = make()
    assert dict((k, v) for k, v, _ in module.CONFIG_FIELDS)["pick_after_mm"] == 12
    assert d.pick_after == 12 and d.pick_limit == 40 and d.eject == 20
    assert d.config_fields() is module.CONFIG_FIELDS


def feed_flickering_card(dispenser, length_mm, gaps, arrives_after_mm=10):
    """Like feed_card, but the beam also reads clear over each (start, width) gap, in mm along the card."""
    blocked_at = []

    def blocked():
        if not blocked_at:
            if dispenser.pick.mm_since(0) < arrives_after_mm:
                return False
            blocked_at.append(dispenser.exit.steps)
        along = dispenser.exit.mm_since(blocked_at[0])
        if along >= length_mm + dispenser.length_offset:
            return False
        return not any(start <= along < start + width for start, width in gaps)

    dispenser._blocked = blocked


def test_brief_beam_flicker_is_not_the_end_of_the_card(make):
    d = make()
    feed_flickering_card(d, 88.9, gaps=[(0.5, 1.5)])     # clear for 1.5 mm at the very start
    d.dispense(1)
    assert d.last_result == "dealt"
    assert not any(coils(d))


def test_a_long_clear_still_ends_the_card(make):
    d = make()
    feed_flickering_card(d, 88.9, gaps=[(30, 8)])        # clear for 8 mm, longer than the grace
    d.dispense(1)
    assert d.last_result == "short read"


def test_grace_can_be_changed(make):
    d = make(beam_clear_grace_mm=10)
    feed_flickering_card(d, 88.9, gaps=[(30, 8)])
    d.dispense(1)
    assert d.last_result == "dealt"
