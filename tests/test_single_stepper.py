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
