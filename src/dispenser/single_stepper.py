import board
import motor
from src.config import Config
from dispenser.base import Dispenser

def _board_pin(value):
    """Turn a pin from the config (17, "17" or "D17") into a board pin object."""
    if not isinstance(value, (int, str)):
        return value    # already a board pin, as the defaults are
    name = str(value).strip().upper()
    if not name.startswith('D'):
        name = f'D{name}'
    pin = getattr(board, name, None)
    if pin is None:
        raise ValueError(f"Unknown GPIO pin: {value!r}. Use a BCM number such as 17.")
    return pin


# (key, default, what it does): the defaults the class uses and the settings editor shows
CONFIG_FIELDS = [
    ("dispense_delay", 1.0, "Seconds to wait between items when dealing several"),
    ("pin_1", 17, "BCM pin to IN1 of the driver board (17, \"17\" or \"D17\")"),
    ("pin_2", 18, "BCM pin to IN2"),
    ("pin_3", 27, "BCM pin to IN3"),
    ("pin_4", 22, "BCM pin to IN4"),
    ("dispense_steps", 2048, "Steps backward to push an item out"),
    ("retract_steps", 512, "Steps forward afterwards to reset"),
    ("step_delay", 0.002, "Seconds between steps; lower is faster"),
]
_DEFAULTS = {key: default for key, default, _ in CONFIG_FIELDS}


class SingleStepperDispenser(Dispenser):
    def __init__(self, config_prefix=None):
        if config_prefix is None:
            super().__init__()
            prefix = 'dispenser.single_stepper'
        else:
            super().__init__(config_prefix)
            prefix = config_prefix

        config = Config()

        def get_conf(key):
            return config.get(f'{prefix}.{key}', _DEFAULTS[key])
        
        pin1 = get_conf('pin_1')
        pin2 = get_conf('pin_2')
        pin3 = get_conf('pin_3')
        pin4 = get_conf('pin_4')
        self.dispense_steps = get_conf('dispense_steps')
        self.retract_steps  = get_conf('retract_steps')
        self.step_delay     = get_conf('step_delay')

        self.motor = motor.Stepper(*map(_board_pin, (pin1, pin2, pin3, pin4)))

        print(f"Pin_1: {pin1}")
        print(f"Pin_2: {pin2}")
        print(f"Pin_3: {pin3}")
        print(f"Pin_4: {pin4}")
        print(f"Dispense Steps: {self.dispense_steps}")
        print(f"Retract Steps: {self.retract_steps}")
        print(f"Delay: {self.step_delay}")
        print("")
        

    def config_fields(self):
        return CONFIG_FIELDS

    def shutdown(self):
        self.motor.close()

    def _dispense_one(self):
        """
        Performs a single dispense.
        """
        print("Dispensing...")
        self.motor.move_backward(self.dispense_steps, self.step_delay)
        self.motor.move_forward(self.retract_steps, self.step_delay)
