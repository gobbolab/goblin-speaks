import os
import random

import pygame

from audio import envelope


VALID_MODES = ('sequential', 'random')


class SoundBank:
    def __init__(self, name: str, directory: str, mode: str = "sequential", mouth_tracks: bool = True):
        if mode not in VALID_MODES:
            raise ValueError(
                f"Sound bank '{name}' has invalid mode '{mode}'. "
                f"Must be one of: {', '.join(VALID_MODES)}"
            )

        self.name = name
        self.mode = mode
        self._mouth_tracks = mouth_tracks
        self._mouth = {}        # sound -> mouth levels, for lip-sync
        self.directory = directory
        self.files = []         # (file name, path, sound), in playing order
        self._name_to_sound = self._load_sounds(directory)
        self._index = 0

    def _load_sounds(self, directory):
        print(f"Loading sounds from {directory}...")
        name_to_sound = {}
        if not os.path.isdir(directory):
            print(f"  Directory not found: {directory}, creating it.")
            os.makedirs(directory, exist_ok=True)
            return name_to_sound
        for filename in sorted(os.listdir(directory)):
            if filename.lower().endswith(('.mp3', '.wav', '.flac')):
                try:
                    loaded = pygame.mixer.Sound(os.path.join(directory, filename))
                    self.files.append((filename, os.path.join(directory, filename), loaded))
                    self._load_mouth(os.path.join(directory, filename), loaded)
                    stem = os.path.splitext(filename)[0]
                    if stem in name_to_sound:
                        print(f"  Warning: duplicate stem '{stem}' in bank '{self.name}', overwriting")
                    name_to_sound[filename] = loaded
                    name_to_sound[stem] = loaded
                    print(f"  Loaded: {filename}")
                except pygame.error as e:
                    print(f"  Error loading {filename}: {e}")
        return name_to_sound

    def rescan(self):
        """Look at the folder again, after a sound was added from the web page."""
        # built apart and swapped in, so that a sound being picked meanwhile never sees a half-empty bank
        fresh = SoundBank(self.name, self.directory, self.mode, self._mouth_tracks)
        self._index = 0
        self._mouth, self._name_to_sound, self.files = fresh._mouth, fresh._name_to_sound, fresh.files

    def _load_mouth(self, path, sound):
        try:
            levels = envelope.for_sound(path, sound, pygame.mixer.get_init(), self._mouth_tracks)
        except Exception as error:      # lip-sync is optional; the sound must still load
            print(f"  No mouth track for {os.path.basename(path)}: {type(error).__name__}: {error}")
            return
        if levels is not None:
            self._mouth[sound] = levels

    @property
    def makes_mouth_tracks(self) -> bool:
        return self._mouth_tracks

    def set_makes_mouth_tracks(self, on: bool):
        """Turn generating on or off. Turning it on makes the missing tracks now; saved ones are kept either way."""
        self._mouth_tracks = on
        if on:
            for _, path, sound in self.files:
                self._load_mouth(path, sound)

    def set_mouth_levels(self, sound, levels):
        """Use these levels for the sound from now on, as after editing its track."""
        self._mouth[sound] = levels

    def mouth_levels(self, sound):
        """How open the mouth should be while this sound plays, every envelope.STEP seconds, or None."""
        return self._mouth.get(sound)

    def get_sound(self):
        if not self.files:
            return None
        if self.mode == 'random':
            return random.choice(self.files)[2]

        sound = self.files[self._index][2]
        self._index = (self._index + 1) % len(self.files)
        return sound

    def get_sound_by_name(self, name: str):
        return self._name_to_sound.get(name)

    def __len__(self):
        return len(self.files)
