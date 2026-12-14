import sys
import types

import pytest

sys.modules.setdefault("pygame", types.ModuleType("pygame"))

from animatronic import i2c_check


def board(mode=0x01, prescale=121, channels=None):
    """A fake PCA9685: read(address, register, length)."""
    channels = channels or {}

    def read(address, register, length):
        assert address == 0x40
        if register == i2c_check.MODE1:
            return bytes([mode])
        if register == i2c_check.PRESCALE:
            return bytes([prescale])
        number = (register - i2c_check.LED0_ON_L) // 4
        return bytes(channels.get(number, [0, 0x10, 0, 0x10]))      # full off unless set
    return read


def test_frequency_and_pulse_widths():
    assert i2c_check.frequency(121) == pytest.approx(50.03, abs=0.01)
    assert i2c_check.frequency(30) == pytest.approx(197, abs=1)         # the power-on default, about 200 Hz
    assert i2c_check.pulse_us([0, 0, 0x33, 0x01], 50.03) == pytest.approx(1500, abs=10)     # 307 ticks
    assert i2c_check.pulse_us([0, 0x10, 0, 0], 50) == pytest.approx(20000)                  # full on
    assert i2c_check.pulse_us([0, 0, 0, 0x10], 50) is None                                   # full off
    assert i2c_check.pulse_us([0, 0, 0, 0], 50) is None


def test_a_healthy_board_reports_its_state_and_each_servos_pulse():
    read = board(channels={1: [0, 0, 0x33, 0x01]})
    lines = i2c_check.describe([0x40, 0x70], read, {"arm": 0, "mouth": 1})
    text = "\n".join(lines)
    assert "0x40, 0x70" in text and "found at 0x40" in text
    assert "50 Hz" in text and "awake" in text and "reset" not in text
    assert "Channel 0 (arm): no pulse" in text
    assert "Channel 1 (mouth): pulse 1498 µs, about 90°" in text


@pytest.mark.parametrize("mode, prescale", [(0x11, 30), (0x01, 30), (0x11, 121)])
def test_a_board_that_has_been_reset_is_called_out(mode, prescale):
    text = "\n".join(i2c_check.describe([0x40], board(mode, prescale), {"mouth": 1}))
    assert "has been reset" in text and "power" in text


def test_nothing_on_the_bus_and_nothing_at_the_boards_address():
    assert "No I2C device answered" in "\n".join(i2c_check.describe([], None, {}))
    text = "\n".join(i2c_check.describe([0x41], None, {}))
    assert "Nothing at 0x40" in text and "0x41" in text
