import pytest
from textual.widgets import Digits, Input, Static

from test_actions import Action, AdjustAction, actions_for
from tui import TestApp
from tui.servo_screen import ServoJog, ServoScreen


class Servo:
    actuation_range = 180

    def __init__(self, angle=None):
        self.angle, self.sent = angle, []

    def __setattr__(self, name, value):
        if name == "angle" and "sent" in self.__dict__:
            self.sent.append(value)
        object.__setattr__(self, name, value)


MARKS = [("c", "closed", "closed_key", 70), ("o", "open", "open_key", 180)]


def jog(servo=None, base=70):
    return ServoJog(servo or Servo(), base, MARKS)


def test_nothing_is_sent_until_the_first_move():
    servo = Servo()
    model = jog(servo)
    assert (model.angle, model.sent, servo.sent) == (70, False, [])
    model.move_by(1)
    assert (model.angle, model.sent, servo.sent) == (71, True, [71])


def test_it_starts_from_the_servos_own_angle():
    model = jog(Servo(angle=120))
    assert (model.angle, model.sent) == (120, True)


def test_moves_are_kept_inside_the_servos_range():
    servo = Servo(angle=5)
    model = jog(servo)
    model.move_by(-10), model.move_by(-1)
    assert servo.sent == [0, 0]
    model = jog(Servo(angle=175))
    model.move_by(10), model.move_by(10)
    assert model.angle == 180


def test_marks_need_a_sent_angle_and_swap_needs_both():
    model = jog()
    assert model.mark("c") is None and model.marked == {}        # not moved yet
    model.move_by(-2)
    assert model.mark("c") == "closed" and model.mark("x") is None
    assert model.swap() is False
    model.move_by(10)
    model.mark("o")
    assert model.marked == {"closed_key": 68, "open_key": 78}
    assert model.swap() and model.angle == 68
    assert model.swap() and model.angle == 78


class Body:
    def __init__(self):
        self.servo = Servo()

    def test_actions(self):
        return [AdjustAction("Set Angles", self.servo, "Mouth servo", 70, MARKS, channel=1, channel_key="mouth_pin")]


class Player:
    sequence_names = []

    def __init__(self, components):
        self.components = components


def text_of(app, selector):
    widget = app.screen.query_one(selector)
    return str(widget.render()) if not isinstance(widget, Digits) else str(widget.value)


async def open_screen(pilot, app):
    await pilot.press("right", "enter")             # components -> actions, then run the first one
    await pilot.pause(0.1)
    assert isinstance(app.screen, ServoScreen)


@pytest.mark.asyncio
async def test_keys_move_mark_and_report_to_the_log():
    body = Body()
    app = TestApp(Player({"body": body}), "v")
    async with app.run_test(size=(120, 40)) as pilot:
        await open_screen(pilot, app)
        assert text_of(app, "#angle") == "70" and "not been told an angle" in text_of(app, "#note")
        assert "expects this servo on channel 1 (mouth_pin)" in text_of(app, "#channel")
        await pilot.press("left", "left")
        assert body.servo.sent == [69, 68] and text_of(app, "#angle") == "68"
        await pilot.press("c")
        assert "Marked closed at 68" in text_of(app, "#note")
        await pilot.press("up", "o", "right")
        assert body.servo.sent[-2:] == [78, 79]
        await pilot.press("t")
        assert body.servo.sent[-1] == 68                      # swapped to the marked closed angle
        assert "O" in text_of(app, "#gauge") and "closed" in text_of(app, "#marks")
        await pilot.press("escape")
        assert isinstance(app.screen, ServoScreen)                 # unsaved marks: Esc asks first
        assert "not saved" in text_of(app, "#note")
        await pilot.press("escape")
        await pilot.pause(0.1)
        assert not isinstance(app.screen, ServoScreen)
        log = "\n".join(line.text for line in app.query_one("#log").lines)
        assert "Not saved" in log
        assert "closed_key: 68      (the config had 70)" in log
        assert "open_key: 78      (the config had 180)" in log


@pytest.mark.asyncio
async def test_g_types_an_angle_and_escape_only_cancels_the_typing():
    body = Body()
    app = TestApp(Player({"body": body}), "v")
    async with app.run_test(size=(120, 40)) as pilot:
        await open_screen(pilot, app)
        await pilot.press("g", "1", "2", "5", "enter")
        assert body.servo.sent == [125] and text_of(app, "#angle") == "125"
        await pilot.press("g", "9", "escape")
        assert isinstance(app.screen, ServoScreen) and body.servo.sent == [125]
        assert not app.screen.query_one("#entry", Input).has_focus
        await pilot.press("g", "9", "9", "9", "enter")
        assert body.servo.sent[-1] == 180                      # clamped to the range
        await pilot.press("escape")
        await pilot.pause(0.1)
        assert not isinstance(app.screen, ServoScreen)


@pytest.mark.asyncio
async def test_marking_before_the_first_move_is_refused():
    body = Body()
    app = TestApp(Player({"body": body}), "v")
    async with app.run_test(size=(120, 40)) as pilot:
        await open_screen(pilot, app)
        await pilot.press("c")
        assert "Move the servo first" in text_of(app, "#note") and body.servo.sent == []
        await pilot.press("escape")
        await pilot.pause(0.1)
        log = "\n".join(line.text for line in app.query_one("#log").lines)
        assert "nothing marked" in log


@pytest.mark.asyncio
async def test_enter_saves_the_marked_angles_to_the_config_and_reloads(tmp_path):
    import yaml
    path = tmp_path / "config.yml"
    path.write_text("components:\n  body:\n    type: animatronic\n    mouth_pin: 1\n")
    reloaded = []
    body = Body()
    app = TestApp(Player({"body": body}), "v", config_path=path, reloader=lambda old: reloaded.append(old) or old)
    async with app.run_test(size=(120, 40)) as pilot:
        await open_screen(pilot, app)
        await pilot.press("left", "c", "up", "o")
        await pilot.press("enter")
        await pilot.pause(0.3)
        assert not isinstance(app.screen, ServoScreen)
        log = "\n".join(line.text for line in app.query_one("#log").lines)
        assert "Saved to the config under components.body" in log
        assert "closed_key: 69      (the config had 70)" in log
        for _ in range(50):
            if reloaded:
                break
            await pilot.pause(0.05)
    saved = yaml.safe_load(path.read_text())
    assert saved["components"]["body"] == {"type": "animatronic", "mouth_pin": 1, "closed_key": 69, "open_key": 79}
    assert (tmp_path / "config.yml.bak").exists() and len(reloaded) == 1


@pytest.mark.asyncio
async def test_enter_with_nothing_marked_does_not_save_or_close(tmp_path):
    path = tmp_path / "config.yml"
    app = TestApp(Player({"body": Body()}), "v", config_path=path)
    async with app.run_test(size=(120, 40)) as pilot:
        await open_screen(pilot, app)
        await pilot.press("left", "enter")
        assert isinstance(app.screen, ServoScreen) and "Nothing marked" in text_of(app, "#note")
        assert not path.exists()


@pytest.mark.asyncio
async def test_an_unwritable_config_is_reported_and_the_values_are_shown(tmp_path):
    path = tmp_path / "missing_folder" / "config.yml"
    app = TestApp(Player({"body": Body()}), "v", config_path=path)
    async with app.run_test(size=(120, 40)) as pilot:
        await open_screen(pilot, app)
        await pilot.press("left", "c", "enter")
        await pilot.pause(0.2)
        log = "\n".join(line.text for line in app.query_one("#log").lines)
        assert "Could not save" in log and "closed_key: 69" in log


class Loose(Servo):
    """A servo whose board cannot be reached."""
    broken = False

    def __setattr__(self, name, value):
        if name == "angle" and self.__dict__.get("broken"):
            raise OSError(121, "Remote I/O error")
        super().__setattr__(name, value)


@pytest.mark.asyncio
async def test_a_servo_that_cannot_be_reached_is_a_message_not_a_crash():
    body = Body()
    body.servo = Loose()
    app = TestApp(Player({"body": body}), "v")
    async with app.run_test(size=(120, 40)) as pilot:
        await open_screen(pilot, app)
        await pilot.press("right")
        assert text_of(app, "#angle") == "71"
        body.servo.broken = True
        await pilot.press("right", "g", "9", "0", "enter")
        assert isinstance(app.screen, ServoScreen)                  # still here
        assert "Could not reach the servo: OSError" in text_of(app, "#note")
        assert text_of(app, "#angle") == "71"                       # the screen still shows where it really is
        body.servo.broken = False
        await pilot.press("right")
        assert text_of(app, "#angle") == "72"


def test_a_failed_send_leaves_the_jog_where_it_was():
    servo = Loose()
    model = jog(servo)
    model.move_by(1)
    servo.broken = True
    with pytest.raises(OSError):
        model.move_by(5)
    assert (model.angle, servo.sent) == (71, [71])


def test_the_controls_have_each_key_styled_apart_from_its_meaning():
    keys = ServoScreen("Arm servo", jog())._keys_text()
    assert "mark as closed" in keys.plain and "Esc" in keys.plain
    assert all("bold" in str(span.style) for span in keys.spans)
    assert len(keys.spans) >= 7                                   # every key has its own highlight


@pytest.mark.asyncio
async def test_the_controls_area_is_titled():
    app = TestApp(Player({"body": Body()}), "v")
    async with app.run_test(size=(120, 40)) as pilot:
        await open_screen(pilot, app)
        assert app.screen.query_one("#keys").border_title == "Controls"
