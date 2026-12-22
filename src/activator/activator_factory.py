from config import Config
from plugin.factory import create_component, shut_down_quietly
from .gpiozero_button import GpioZeroButton
from .base import Activator


class ActivatorFactory:
    """Factory for creating activator instances based on configuration"""

    _activators = {
        'gpiozero_button': GpioZeroButton,
    }

    @staticmethod
    def create(activator_type: str = None, config_prefix: str = None) -> object:
        return create_component('activator', ActivatorFactory._activators, Activator,
                                activator_type, config_prefix, default_type='gpiozero_button', announce=True)

    @staticmethod
    def create_all() -> list:
        config = Config()
        activators_config = config.get('activators', {})
        result = []
        try:
            for name, act_config in activators_config.items():
                if not isinstance(act_config, dict):
                    raise ValueError(f"Activator '{name}' needs settings with at least a 'type' and a 'sequence'")
                act_type = act_config.get('type')
                sequence_name = act_config.get('sequence')
                if not sequence_name:
                    raise ValueError(f"Activator '{name}' is missing a 'sequence' field")
                activator = ActivatorFactory.create(act_type, config_prefix=f'activators.{name}')
                try:
                    activator.name = name       # the play log names the source of each play
                except AttributeError:
                    pass
                result.append((activator, sequence_name))
        except BaseException:
            shut_down_quietly(activator for activator, _ in result)
            raise
        return result
