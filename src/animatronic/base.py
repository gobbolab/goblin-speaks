from abc import ABC, abstractmethod

class Animatronic(ABC):
    @staticmethod
    def seconds_of(audio_data) -> float:
        """How long the audio lasts: audio_data is a number of seconds or an audio result, which is one."""
        return float(audio_data)

    @abstractmethod
    def test(self):
        """
        Abstract method to run a diagnostic test on the animatronic.
        """
        pass