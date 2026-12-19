from plugin.factory import create_component
from .gs_body import GSBody
from .base import Animatronic


class AnimatronicFactory:
    """Factory for creating animatronic instances based on configuration"""

    _animatronics = {
        'gs_body': GSBody,
    }

    @staticmethod
    def create(animatronic_type: str = None, config_prefix: str = None) -> object:
        return create_component('animatronic', AnimatronicFactory._animatronics, Animatronic,
                                animatronic_type, config_prefix, default_type='gs_body')
