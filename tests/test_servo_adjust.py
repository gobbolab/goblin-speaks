import pytest

from animatronic.servo_adjust import adjust_servo

LEFT, RIGHT, UP, DOWN = b'\x1b[D', b'\x1b[C', b'\x1b[A', b'\x1b[B'


class Servo:
    actuation_range = 180

    def __init__(self, angle=None):
        self.angle, self.sent = angle, []

    def __setattr__(self, name, value):
        if name == "angle" and "sent" in self.__dict__:
            self.sent.append(value)
        object.__setattr__(self, name, value)


def run(servo, keys, marks=(("c", "closed", "closed_key"), ("o", "open", "open_key")), base=70):
    feed = iter(keys)
    output = []
    marked = adjust_servo(servo, "Mouth", base, list(marks), lambda: next(feed),
                          out=lambda text="", **kw: output.append(text))
    return marked, output


def test_nothing_is_sent_until_the_first_move():
    servo = Servo()
    marked, output = run(servo, [b'q'])
    assert servo.sent == [] and marked == {}
    assert "70° (not sent yet" in output[2]


def test_arrows_move_one_degree_and_up_down_ten():
    servo = Servo()
    run(servo, [RIGHT, RIGHT, LEFT, UP, DOWN, DOWN, b'q'])
    assert servo.sent == [71, 72, 71, 81, 71, 61]


def test_it_starts_from_the_servos_current_angle():
    servo = Servo(angle=120)
    run(servo, [RIGHT, b'q'])
    assert servo.sent == [121]


def test_marks_are_returned_and_t_swaps_between_them():
    servo = Servo()
    marked, _ = run(servo, [LEFT, LEFT, b'c', UP, UP, b'o', b't', b't', b'q'])
    assert marked == {"closed_key": 68, "open_key": 88}
    assert servo.sent[-2:] == [68, 88]


def test_marking_before_moving_is_refused():
    marked, output = run(Servo(), [b'c', b'q'])
    assert marked == {} and "move it first" in output[-2]


def test_swapping_needs_both_marks():
    _, output = run(Servo(), [RIGHT, b'c', b't', b'q'])
    assert "mark both angles first" in output[-2]


def test_the_angle_is_kept_between_zero_and_the_servos_range():
    servo = Servo(angle=5)
    run(servo, [DOWN, DOWN, b']' , b']', b'q'], base=5)
    assert servo.sent == [0, 0, 10, 20]
    servo = Servo(angle=175)
    run(servo, [UP, UP, b'q'])
    assert servo.sent == [180, 180]


def test_g_goes_to_a_typed_angle():
    servo = Servo()
    run(servo, [b'g', b'1', b'2', b'9', b'\x7f', b'5', b'\r', b'q'])
    assert servo.sent == [125]
    servo = Servo()
    run(servo, [b'g', b'9', b'\x1b', b'q'])          # Esc cancels typing, not the tool
    assert servo.sent == []
    servo = Servo()
    run(servo, [b'g', b'9', b'9', b'9', b'\r', b'q'])
    assert servo.sent == [180]


def test_gs_body_reports_the_marked_angles_for_the_config(monkeypatch, capsys):
    import sys, types
    sys.modules.setdefault("pygame", types.ModuleType("pygame"))
    from animatronic import gs_body
    import keys

    class Body:
        mouth_closed_angle, mouth_open_angle = 70, 180
        mouth = Servo()
        _set_angles = gs_body.GSBody._set_angles
    keys_to_press = iter([LEFT, b'c', UP, b'o', b'q'])

    class FakeKeys:
        def __enter__(self): return lambda: next(keys_to_press)
        def __exit__(self, *a): return False
    monkeypatch.setattr(keys, "single_keys", lambda: FakeKeys())
    Body()._set_angles(Body.mouth, "Mouth", 70, [("c", "closed", "mouth_closed_angle"), ("o", "open", "mouth_open_angle")])
    out = capsys.readouterr().out
    assert "mouth_closed_angle: 69      (now 70)" in out
    assert "mouth_open_angle: 79      (now 180)" in out
    assert "Nothing has been saved" in out
