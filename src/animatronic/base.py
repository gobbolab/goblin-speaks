from abc import ABC, abstractmethod

class Animatronic(ABC):
    @abstractmethod
    def animate(self, audio_data):
        """
        Abstract method to animate the animatronic along with some audio.
        audio_data is what audio.play_sequence returned, or just a number of seconds.
        Use seconds_of(audio_data) for how long to animate.
        """
        pass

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