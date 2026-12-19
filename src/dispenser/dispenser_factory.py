from plugin.factory import create_component
from .single_stepper import SingleStepperDispenser
from .two_motor_card import TwoMotorCardDispenser
from .base import Dispenser


class DispenserFactory:
    """Factory for creating dispenser instances based on configuration"""

    _dispensers = {
        'single_stepper': SingleStepperDispenser,
        'two_motor_card': TwoMotorCardDispenser,
    }

    @staticmethod
    def create(dispenser_type: str = None, config_prefix: str = None) -> object:
        return create_component('dispenser', DispenserFactory._dispensers, Dispenser,
                                dispenser_type, config_prefix, default_type='single_stepper')
