"""Sounds and mouth tracks for the web page: list, play, upload, download, edit the mouth."""
import math
import os
import re
import tempfile

from audio import envelope
from .controller import WebError

EXTENSIONS = ('.mp3', '.wav', '.flac')
MAX_UPLOAD = 60 * 1024 * 1024
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._()+-]{0,100}")
MAX_LEVELS = 20000


class Sounds:
    def __init__(self, controller):
        self.c = controller

    def _audio(self):
        audio = self.c.player.components.get("audio")
        if audio is None:
            raise WebError("There is no audio player loaded.", 404)
        return audio

    def _bank(self, name):
        audio = self._audio()
        try:
            return audio, audio.bank(name)
        except KeyError:
            raise WebError(f"There is no sound bank '{name}'.", 404)

    def _sound(self, bank_name, file):
        audio, bank = self._bank(bank_name)
        for name, path, sound in bank.files:
            if name == file:
                return audio, bank, path, sound
        raise WebError(f"There is no sound '{file}' in '{bank_name}'.", 404)

    def listing(self):
        audio = self._audio()
        banks = []
        for name in audio.bank_names:
            bank = audio.bank(name)
            banks.append({"name": name, "mode": bank.mode, "mouth_tracks": bank.makes_mouth_tracks,
                          "sounds": [{"file": f, "seconds": round(sound.get_length(), 1),
                                      "mouth": bank.mouth_levels(sound) is not None}
                                     for f, _, sound in bank.files]})
        return {"banks": banks}

    def play(self, bank, file):
        self.c._guard()
        audio, _, _, _ = self._sound(bank, file)
        self.c._hardware_free("a sound")
        audio.play(bank, file)
        return {"ok": True}

    def lip_sync(self, entry, index, bank, file):
        """Play a sound with the head's mouth following it: the component's own lip-sync action."""
        self.c._guard()
        _, action = self.c._action(entry, index, "lipsync")
        self._sound(bank, file)
        self.c._hardware_free("lip-sync")
        from test_actions import Action
        self.c._start(Action(f"Lip-Sync: {bank} / {file}", lambda: action.play(bank, file)))
        return {"ok": True}

    def lip_sync_actions(self):
        return [{"entry": label, "index": i, "label": a.label}
                for label, _, actions in self.c.entries for i, a in enumerate(actions)
                if a.__class__.__name__ == "LipSyncAction"]

    # -- files -----------------------------------------------------------------------------------------
    def path_of(self, bank, file):
        return self._sound(bank, file)[2]

    def upload(self, bank_name, file, body):
        self.c._guard()
        audio, bank = self._bank(bank_name)
        if not NAME.fullmatch(file or "") or not file.lower().endswith(EXTENSIONS):
            raise WebError(f"The file name must be letters, digits, spaces or . _ ( ) + - and end in "
                           f"{', '.join(EXTENSIONS)}.")
        if not body:
            raise WebError("The file is empty.")
        if len(body) > MAX_UPLOAD:
            raise WebError("The file is larger than 60 MB.", 413)
        self.c._hardware_free("loading sounds")
        os.makedirs(bank.directory, exist_ok=True)
        target = os.path.join(bank.directory, file)
        replaced = os.path.exists(target)
        fd, temp = tempfile.mkstemp(dir=bank.directory, prefix=".upload-")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(body)
            os.replace(temp, target)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
        audio.stop()
        bank.rescan()
        print(f"Sound '{file}' {'replaced in' if replaced else 'added to'} bank '{bank_name}' from the web page.")
        return {"ok": True, "replaced": replaced}

    # -- mouth track -----------------------------------------------------------------------------------
    def mouth(self, bank_name, file):
        import pygame
        _, bank, path, sound = self._sound(bank_name, file)
        saved = envelope.read_saved(path)
        levels = list(saved if saved is not None else bank.mouth_levels(sound) or [])
        loudness = envelope.from_sound(sound, pygame.mixer.get_init()) or []
        return {"seconds": sound.get_length(), "step": envelope.STEP, "levels": levels,
                "loudness": [round(v, 2) for v in loudness], "saved": saved is not None}

    def save_mouth(self, bank_name, file, levels):
        self.c._guard()
        _, bank, path, sound = self._sound(bank_name, file)
        if not isinstance(levels, list) or not levels or len(levels) > MAX_LEVELS or not all(
                isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in levels):
            raise WebError("The mouth track must be a list of numbers from 0 to 1.")
        track = envelope.MouthTrack(round(min(1.0, max(0.0, v)), 2) for v in levels)
        try:
            envelope.write(path, track)
        except OSError as error:
            raise WebError(f"Could not save the mouth track: {error}", 500)
        bank.set_mouth_levels(sound, track)
        return {"ok": True}
