import os
import threading
import time

os.environ['PYGAME_HIDE_SUPPORT_PROMPT'] = "hide"
import pygame
from config import Config
from audio import envelope
from audio.sound_bank import SoundBank
from terminal_helper import print_header


# (key, default, what it does): the settings editor shows these under audio_player
CONFIG_FIELDS = [
    ("sounds_dir", "~/.goblin-speaks/sounds", "Folder holding one sub-folder of sounds per bank"),
    ("sound_banks", {}, "The banks: name -> {mode: random | sequential, mouth_tracks: true | false}"),
    ("mouth_tracks", True, "Make lip-sync mouth tracks at start-up for banks that do not set their own mouth_tracks"),
]


class PlayedSequence(float):
    """What play and play_sequence return: the total length in seconds, which is the float itself, and

    starts  the second each bank's sound begins at (a bank named twice keeps its first)
    mouth   how open the mouth should be over the whole run, every 0.05 s, or None when no sound has one
    ends    the second each bank's sound is over at (a bank named twice keeps its first)
    spans   [(bank, start second, end second)] in play order, one for each sound that was played
    """

    def __new__(cls, total, starts, mouth=None, spans=None):
        played = super().__new__(cls, total)
        played.starts = starts
        played.mouth = mouth
        played.spans = list(spans or [])
        played.ends = {}
        for bank, _start, end in played.spans:
            played.ends.setdefault(bank, end)
        return played


def split_ref(ref):
    """'fortune' -> ('fortune', None); 'fortune/greeting' -> ('fortune', 'greeting'): a bank, and optionally one sound in it."""
    bank, _, file_name = str(ref).partition('/')
    return bank, (file_name or None)


class AudioPlayer:
    def __init__(self):
        config = Config()

        sounds_dir = config.get('audio_player.sounds_dir', CONFIG_FIELDS[0][1])
        sounds_dir = os.path.expanduser(sounds_dir)

        banks_config = config.get('audio_player.sound_banks', {})
        self.mouth_tracks = config.get('audio_player.mouth_tracks', CONFIG_FIELDS[2][1])

        print("")
        print_header("LOADING AUDIO PLAYER")
        print(f"Sounds directory: {sounds_dir}")

        pygame.mixer.pre_init(44100, -16, 1, 2048)
        if not pygame.mixer.get_init():
            pygame.mixer.init()

        self._banks = self._init_banks(banks_config, sounds_dir)
        self._stopped = threading.Event()      # set by stop(), to end a sequence that is playing

        print("Loaded soundbanks:")
        for name, bank in self._banks.items():
            print(f"  {name}: {len(bank)} sounds")
        print("")

    def bank(self, name) -> SoundBank:
        return self._banks[name]

    def config_fields(self):
        return CONFIG_FIELDS

    @property
    def bank_names(self) -> list[str]:
        return list(self._banks.keys())

    def _init_banks(self, banks_config, sounds_dir) -> dict[str, SoundBank]:
        banks = {}
        for bank_name, bank_conf in banks_config.items():
            bank_conf = bank_conf or {}
            bank_dir = os.path.join(sounds_dir, bank_name)
            mode = bank_conf.get('mode', 'sequential')
            mouth_tracks = bank_conf.get('mouth_tracks', self.mouth_tracks)
            if not isinstance(mouth_tracks, bool):
                raise ValueError(f"Sound bank '{bank_name}': mouth_tracks must be true or false")
            banks[bank_name] = SoundBank(bank_name, bank_dir, mode, mouth_tracks)
        return banks

    def play(self, bank_name: str, file_name: str = None, block: bool = False) -> float:
        """
        Plays a sound from the specified sound bank.
        If file_name is given, plays that specific file; otherwise plays the next sound.
        If block is True, waits for the sound to finish before returning.
        Returns the duration of the sound in seconds.
        """
        bank = self._banks.get(bank_name)
        if bank is None:
            print(f"Warning: Unknown sound bank '{bank_name}'.")
            return 0.0

        if file_name is not None:
            sound = bank.get_sound_by_name(file_name)
            if sound is None:
                print(f"Warning: Sound '{file_name}' not found in bank '{bank_name}'.")
                return 0.0
        else:
            sound = bank.get_sound()
            if sound is None:
                print(f"Warning: No sounds loaded in bank '{bank_name}'.")
                return 0.0

        duration = sound.get_length()
        if block:
            self._stopped.clear()       # only a call that waits needs it; a plain play must not cancel a stop
        sound.play()                    # that another sound sequence is waiting on
        if block:
            self._stopped.wait(duration)
        return PlayedSequence(duration, {bank_name: 0.0},
                              envelope.lay_out([(0.0, bank.mouth_levels(sound))], duration))

    def lengths(self, ref: str):
        """(shortest, longest) seconds of the sound a ref like 'bank' or 'bank/file' could play, or None."""
        bank_name, file_name = split_ref(ref)
        bank = self._banks.get(bank_name)
        if bank is None:
            return None
        sounds = [bank.get_sound_by_name(file_name)] if file_name else [sound for _, _, sound in bank.files]
        seconds = [sound.get_length() for sound in sounds if sound is not None]
        return (min(seconds), max(seconds)) if seconds else None

    def stop(self):
        """Silence everything that is playing, and end a sequence of sounds that is part way through."""
        self._stopped.set()
        pygame.mixer.stop()

    def shutdown(self):
        self.stop()

    def test_actions(self):
        """One entry per sound bank, for the test screen."""
        from test_actions import BrowseSoundsAction, MouthEditorAction
        if not self._banks:
            return []
        return [BrowseSoundsAction("Browse Sounds", self, lambda bank, file: self.play(bank, file, block=True)),
                MouthEditorAction(self)]

    def play_sequence(self, sounds: list[str], block: bool = False) -> float:
        """
        Plays one sound from each of the banks in order. An item is a bank ('fortune') or one sound in a bank
        ('fortune/greeting').
        If block is True, plays on the current thread (blocking).
        Otherwise plays on a background thread and returns immediately.
        Returns the total duration in seconds, with a `starts` map of bank name to start time
        that a sequence can use as, for example, $audio_data.starts.post_fortune.
        """
        selected = []
        for item in sounds:
            bank_name, file_name = split_ref(item)
            bank = self._banks.get(bank_name)
            if bank is None:
                print(f"Warning: Unknown sound bank '{bank_name}', skipping.")
                continue
            sound = bank.get_sound_by_name(file_name) if file_name else bank.get_sound()
            if sound is None and file_name:
                print(f"Warning: Sound '{file_name}' not found in bank '{bank_name}', skipping.")
            if sound is not None:
                selected.append((bank_name, sound))

        starts, parts, spans, total_duration = {}, [], [], 0.0
        for bank_name, sound in selected:
            starts.setdefault(bank_name, total_duration)
            parts.append((total_duration, self._banks[bank_name].mouth_levels(sound)))
            spans.append((bank_name, total_duration, total_duration + sound.get_length()))
            total_duration += sound.get_length()
        mouth = envelope.lay_out(parts, total_duration)
        selected = [sound for _, sound in selected]

        self._stopped.clear()

        def _run():
            # each sound starts at its planned second, so small delays do not add up
            began, at = time.monotonic(), 0.0
            for sound in selected:
                if self._stopped.wait(max(0.0, began + at - time.monotonic())):
                    return
                sound.play()
                at += sound.get_length()
            self._stopped.wait(max(0.0, began + at - time.monotonic()))

        if selected:
            if block:
                _run()
            else:
                thread = threading.Thread(target=_run, daemon=True)
                thread.start()

        return PlayedSequence(total_duration, starts, mouth, spans)
