"""Hand-editing a mouth track and playing its sound from any point. No screen, so it can be tested alone."""
import math
import time

from audio.envelope import STEP, MouthTrack

UNDO_LIMIT = 200


class TrackEditor:
    """A sound's mouth levels, a cursor and an optional selection, with undo."""

    def __init__(self, levels, duration, saved=True):
        count = max(1, math.ceil(duration / STEP - 1e-9))
        levels = list(levels)[:count]
        self.levels = levels + [0.0] * (count - len(levels))     # exactly one level per step of the sound
        self.saved = list(self.levels) if saved else None        # what is on disk, None when nothing is
        self.cursor = 0
        self.anchor = None          # other end of the selection
        self._undo = []

    def __len__(self):
        return len(self.levels)

    @property
    def dirty(self):
        return self.levels != self.saved

    def changed(self, index):
        return self.saved is not None and self.levels[index] != self.saved[index]

    def move_to(self, index):
        self.cursor = max(0, min(len(self) - 1, int(index)))

    def toggle_selection(self):
        self.anchor = self.cursor if self.anchor is None else None

    def selection(self):
        """The steps an edit applies to."""
        other = self.cursor if self.anchor is None else self.anchor
        return range(min(self.cursor, other), max(self.cursor, other) + 1)

    def _apply(self, levels):
        if levels != self.levels:
            self._undo = self._undo[-(UNDO_LIMIT - 1):] + [self.levels]
            self.levels = levels

    def _edit(self, change):
        levels = list(self.levels)
        for i in self.selection():
            levels[i] = round(max(0.0, min(1.0, change(levels[i]))), 2)
        self._apply(levels)

    def set_level(self, level):
        self._edit(lambda _: level)

    def nudge(self, amount):
        self._edit(lambda old: old + amount)

    def replace(self, levels):
        """Swap in a whole new track, such as one worked out from the sound again."""
        levels = list(levels)[:len(self)]
        self._apply(levels + [0.0] * (len(self) - len(levels)))

    def undo(self):
        if not self._undo:
            return False
        self.levels = self._undo.pop()
        return True

    def mark_saved(self):
        self.saved = list(self.levels)

    def track(self):
        return MouthTrack(self.levels)


class Transport:
    """Play, pause and seek a decoded sound. pygame cannot start a Sound part way through, so playing
    makes a new one from the samples after the position, and the position is kept by the clock.

    make_sound(bytes) must return something with play() and stop()."""

    def __init__(self, raw, rate, channels, make_sound, clock=time.monotonic):
        self.raw, self.rate, self.frame = raw, rate, 2 * channels      # signed 16-bit
        self.make_sound, self.clock = make_sound, clock
        self.duration = len(raw) // self.frame / rate
        self._position = 0.0
        self._sound = None
        self._began = None

    @property
    def playing(self):
        return self._sound is not None

    def position(self):
        """Seconds into the sound. Stops by itself at the end."""
        if not self.playing:
            return self._position
        position = self._position + self.clock() - self._began
        if position < self.duration:
            return position
        self.pause()
        self._position = self.duration
        return self.duration

    def play(self):
        if self.playing:
            return
        if self._position >= self.duration:
            self._position = 0.0
        rest = self.raw[int(self._position * self.rate) * self.frame:]
        if not rest:
            return
        self._sound = self.make_sound(rest)
        self._sound.play()
        self._began = self.clock()

    def pause(self):
        if not self.playing:
            return
        self._position = min(self.duration, self._position + self.clock() - self._began)
        self._sound.stop()
        self._sound = None

    def toggle(self):
        self.pause() if self.playing else self.play()

    def seek(self, seconds):
        playing = self.playing
        self.pause()
        self._position = max(0.0, min(self.duration, seconds))
        if playing and self._position < self.duration:
            self.play()
