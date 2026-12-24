"""Sounds and mouth tracks for the web page: list, play, upload, download, edit the mouth."""
import math
import os
import re
import shutil
import tempfile

from audio import envelope
from sequence import timeline
from config_file import ConfigChangedError, ConfigFile, ConfigWriteError
from .controller import WebError

EXTENSIONS = ('.mp3', '.wav', '.flac')
MAX_UPLOAD = 60 * 1024 * 1024
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._()+-]{0,100}")
MAX_LEVELS = 20000
BANK_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,39}")
BANKS = "audio_player.sound_banks"


class Sounds:
    def __init__(self, controller):
        self.c = controller

    def _audio(self):
        audio = getattr(self.c.player, "audio", None)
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
        old = open(target, "rb").read() if replaced else None
        fd, temp = tempfile.mkstemp(dir=bank.directory, prefix=".upload-", suffix=os.path.splitext(file)[1].lower())
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(body)
            os.replace(temp, target)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
        audio.stop()
        bank.rescan()
        if file not in [name for name, _, _ in bank.files]:       # the player could not decode it: put things back
            if old is None:
                os.unlink(target)
            else:
                with open(target, "wb") as handle:
                    handle.write(old)
            bank.rescan()
            print(f"Upload refused: the sound player could not read '{file}' (see 'Error loading' above).")
            raise WebError(f"'{file}' could not be read as audio, so nothing was saved. "
                           "Check that it is a valid .mp3, .wav or .flac file.", 400)
        print(f"Sound '{file}' {'replaced in' if replaced else 'added to'} bank '{bank_name}' from the web page.")
        return {"ok": True, "replaced": replaced}

    def delete_sound(self, bank_name, file):
        """Remove one sound, and its saved mouth track. Refused while a sequence names that exact sound."""
        self.c._guard()
        audio, bank, path, _ = self._sound(bank_name, file)
        stem = os.path.splitext(file)[0]
        users = sorted(seq for seq, sequence in self._sequences(self._banks_file())
                       if {f"{bank_name}/{file}", f"{bank_name}/{stem}"} & set(timeline.sound_refs(sequence)))
        if users:
            raise WebError(f"The sequence{'s' if len(users) > 1 else ''} {', '.join(users)} play{'' if len(users) > 1 else 's'} "
                           f"'{file}' by name. Change that first.", 409)
        self.c._hardware_free("deleting a sound")
        audio.stop()
        os.unlink(path)
        for suffix in envelope.MOUTH_SUFFIXES[:1]:
            for extra in (os.path.splitext(path)[0] + suffix, os.path.splitext(path)[0] + suffix + ".bak"):
                if os.path.exists(extra):
                    os.unlink(extra)
        bank.rescan()
        print(f"Sound '{file}' deleted from bank '{bank_name}' from the web page.")
        return {"ok": True, "message": f"Deleted {file}."}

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

    # -- banks: create, rename, remove -----------------------------------------------------------------
    def _bank_name(self, name, what="The bank name"):
        name = str(name or "").strip()
        if not BANK_NAME.fullmatch(name):
            raise WebError(f"{what} must be 1 to 40 letters, digits, spaces, _ or -, starting with a letter or digit.")
        return name

    def _banks_file(self):
        try:
            return ConfigFile(self.c.config_path)
        except Exception as error:
            raise WebError(f"The config file cannot be read: {error}", 500)

    @staticmethod
    def _taken(banks, name, ignore=None):
        return any(k.lower() == name.lower() for k in banks if k != ignore)

    @staticmethod
    def _sequences(file):
        sequences = file.data.get("sequences")
        return list(sequences.items()) if isinstance(sequences, dict) else []

    @classmethod
    def _users(cls, file, bank):
        """The sequences that play the bank."""
        return sorted(name for name, sequence in cls._sequences(file)
                      if bank in map(timeline.bank_of, timeline.sound_refs(sequence)))

    def _save_banks(self, file):
        try:
            return file.save()
        except ConfigChangedError as error:
            raise WebError(str(error), 409)
        except ConfigWriteError as error:
            raise WebError(str(error), 500)

    def create_bank(self, name, mode):
        from audio.sound_bank import VALID_MODES
        name = self._bank_name(name)
        mode = mode or "sequential"
        if mode not in VALID_MODES:
            raise WebError(f"The mode must be one of: {', '.join(VALID_MODES)}.")
        with self.c.exclusive():
            self.c._guard()
            self.c._hardware_free("changing the sound banks")
            file = self._banks_file()
            if self._taken(file.values(BANKS), name):
                raise WebError(f"There is already a bank called '{name}'.", 409)
            file.set(BANKS, name, {"mode": mode})
            print(f"Sound bank '{name}' created from the web page.")
            return self.c.reload(self._save_banks(file))

    def rename_bank(self, name, new_name):
        new_name = self._bank_name(new_name, "The new name")
        audio, bank = self._bank(name)
        with self.c.exclusive():
            self.c._guard()
            self.c._hardware_free("changing the sound banks")
            file = self._banks_file()
            section = file._section(BANKS)
            if name not in section:
                raise WebError(f"'{name}' is not in the config.", 404)
            if new_name == name:
                raise WebError("That is already its name.")
            if self._taken(section, new_name, ignore=name):
                raise WebError(f"There is already a bank called '{new_name}'.", 409)
            old_dir = bank.directory
            new_dir = os.path.join(os.path.dirname(old_dir), new_name)
            if os.path.exists(new_dir) and os.path.normcase(new_dir).lower() != os.path.normcase(old_dir).lower():
                raise WebError(f"A folder called '{new_name}' already exists in the sounds folder. "
                               "Move or remove it first.", 409)
            position = list(section.keys()).index(name)       # the bank keeps its place in the file
            value = section[name]
            section.insert(position, new_name, value)
            del section[name]
            for _, sequence in self._sequences(file):
                timeline.rename_bank(sequence, name, new_name)
            file.dirty = True
            audio.stop()
            moved = os.path.isdir(old_dir)
            try:
                if moved:
                    os.rename(old_dir, new_dir)
                result = self.c.reload(self._save_banks(file))
            except BaseException:
                if moved and os.path.isdir(new_dir) and not os.path.exists(old_dir):
                    os.rename(new_dir, old_dir)         # the config did not change, so the folder must not either
                raise
            print(f"Sound bank '{name}' renamed to '{new_name}' from the web page.")
            return result

    def delete_bank(self, name, delete_files=False):
        audio, bank = self._bank(name)
        with self.c.exclusive():
            self.c._guard()
            self.c._hardware_free("changing the sound banks")
            file = self._banks_file()
            if name not in file.values(BANKS):
                raise WebError(f"'{name}' is not in the config.", 404)
            users = self._users(file, name)
            if users:
                raise WebError(f"The sequence{'s' if len(users) > 1 else ''} {', '.join(users)} still "
                               f"{'play' if len(users) > 1 else 'plays'} '{name}'. Change that first.", 409)
            file.unset(BANKS, name)
            audio.stop()
            directory = bank.directory
            result = self.c.reload(self._save_banks(file))
            print(f"Sound bank '{name}' removed from the web page.")
            if delete_files and os.path.basename(directory.rstrip(os.sep)) == name and os.path.isdir(directory):
                shutil.rmtree(directory, ignore_errors=True)
                print(f"Deleted its sounds ({directory}).")
            return result
