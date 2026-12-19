import types

import pytest

from dispenser import single_stepper


@pytest.fixture(autouse=True)
def pins(monkeypatch):
    monkeypatch.setattr(single_stepper.board, "D17", "pin17", raising=False)


@pytest.mark.parametrize("value", [17, "17", "D17", "d17"])
def test_config_values_become_board_pins(value):
    assert single_stepper._board_pin(value) == "pin17"


def test_board_pins_pass_through():
    pin = object()
    assert single_stepper._board_pin(pin) is pin


def test_unknown_pin():
    with pytest.raises(ValueError, match="99"):
        single_stepper._board_pin(99)


def test_declared_defaults_are_the_ones_used(monkeypatch):
    from config import Config
    from animatronic import gs_body
    from audio import audio_player
    for number in (17, 18, 27, 22):
        monkeypatch.setattr(single_stepper.board, f"D{number}", f"pin{number}", raising=False)
    monkeypatch.setattr(single_stepper.motor, "Stepper", lambda *pins: pins)
    Config._instance = object.__new__(Config)
    Config._instance._config = {}
    try:
        stepper = single_stepper.SingleStepperDispenser(config_prefix="components.x")
        assert stepper.motor == ("pin17", "pin18", "pin27", "pin22")
        defaults = {k: v for k, v, _ in stepper.config_fields()}
        assert (stepper.dispense_steps, stepper.retract_steps, stepper.step_delay) == (
            defaults["dispense_steps"], defaults["retract_steps"], defaults["step_delay"])

        class Kit:
            def __init__(self, channels):
                self.servo = {i: types.SimpleNamespace(set_pulse_width_range=lambda *a: None) for i in range(16)}
        monkeypatch.setattr(gs_body, "ServoKit", Kit)
        body = gs_body.GSBody(config_prefix="components.y")
        for key, default, _ in body.config_fields():
            assert getattr(body, key) == default, key
        assert audio_player.CONFIG_FIELDS[0][0] == "sounds_dir"
    finally:
        Config._instance = None
