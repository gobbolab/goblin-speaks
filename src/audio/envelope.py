"""Turn a sound into mouth movement: how open the mouth should be, 20 times a second.

The method: the loudness (RMS) of each 50 ms of the sound, scaled so that the 95th percentile
loudness is fully open, with anything under 15% held shut. Uses only the standard library,
working on the samples pygame has already decoded, so it handles whatever pygame can play.
"""
import json
import math
import operator
import os
import sys
from array import array

STEP = 0.05         # seconds per mouth update
GATE = 0.15         # levels below this are a closed mouth
MOUTH_SUFFIXES = ('.mouth.json', '.json')      # our file first, then the output of an offline script


class MouthTrack(list):
    """Mouth openness from 0 (shut) to 1 (open), one number every `step` seconds."""

    step = STEP


def levels_from_samples(raw: bytes, rate: int, channels: int = 1, step: float = STEP, gate: float = GATE):
    """Mouth levels for signed 16-bit samples (the machine's byte order), channels interleaved."""
    samples = array('h')
    samples.frombytes(raw[:len(raw) // 2 * 2])
    if channels > 1:
        samples = [sum(frame) / channels for frame in zip(*(samples[c::channels] for c in range(channels)))]
    size = max(1, int(rate * step))
    loudness = []
    for start in range(0, len(samples), size):
        window = samples[start:start + size]
        loudness.append(math.sqrt(sum(map(operator.mul, window, window)) / len(window)))
    if not loudness:
        return MouthTrack()
    reference = _percentile(loudness, 95)
    if reference <= 0:
        return MouthTrack([0.0] * len(loudness))
    levels = (min(1.0, value / reference) for value in loudness)
    return MouthTrack(round(level, 2) if level >= gate else 0.0 for level in levels)


def _percentile(values, percent):
    """Linear interpolation between the closest ranks, the same as numpy's default."""
    ordered = sorted(values)
    position = (len(ordered) - 1) * percent / 100
    low = math.floor(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def read_saved(audio_path):
    """Levels saved next to a sound, if they are newer than the sound, else None."""
    stem = os.path.splitext(audio_path)[0]
    for suffix in MOUTH_SUFFIXES:
        path = stem + suffix
        try:
            if os.path.getmtime(path) < os.path.getmtime(audio_path):
                continue
            with open(path) as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            continue
        if isinstance(data, list) and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in data):
            return MouthTrack(min(1.0, max(0.0, v)) for v in data)
        print(f"  Ignoring {os.path.basename(path)}: it should be a list of numbers from 0 to 1.")
    return None


def save(audio_path, levels):
    """Keep the levels next to the sound so they are not worked out again. Failing to write is fine."""
    path = os.path.splitext(audio_path)[0] + MOUTH_SUFFIXES[0]
    try:
        with open(path, 'w') as handle:
            json.dump(list(levels), handle)
    except OSError as error:
        print(f"  Could not save {os.path.basename(path)} ({error}); it will be worked out again next start.")


def for_sound(audio_path, sound, mixer_format):
    """Levels for a loaded pygame sound: from the saved file, or worked out from its samples and saved.
    mixer_format is pygame.mixer.get_init(): (rate, format, channels). None if it cannot be done."""
    saved = read_saved(audio_path)
    if saved is not None:
        return saved
    if not mixer_format:
        return None
    rate, sample_format, channels = mixer_format
    if sample_format != -16:
        print(f"  No mouth track for {os.path.basename(audio_path)}: the mixer is not 16-bit.")
        return None
    levels = levels_from_samples(sound.get_raw(), rate, channels)
    save(audio_path, levels)
    return levels


def lay_out(parts, total):
    """One track for a whole run of sounds. parts: [(start second, levels or None)]. None if no sound has levels."""
    if not any(levels for _, levels in parts):
        return None
    track = MouthTrack([0.0] * math.ceil(total / STEP - 1e-9))
    for start, levels in parts:
        first = round(start / STEP)
        for i, level in enumerate(levels or ()):
            if first + i < len(track):
                track[first + i] = level
    return track
