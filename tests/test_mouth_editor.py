import json
import os
import sys
import time
import types
from array import array

import pytest
import yaml

sys.modules.setdefault("pygame", types.ModuleType("pygame"))

from audio import envelope, sound_bank
from audio.mouth_edit import TrackEditor, Transport
from test_actions import MouthEditorAction
from tui import TestApp, mouth_screen

RATE = 1000


def tone(seconds, amplitude=5000):
    return array('h', [amplitude if i % 2 else -amplitude for i in range(int(seconds * RATE))]).tobytes()


class FakeSound:
    def __init__(self, path=None, buffer=None):
        self.raw = tone(0.5) if buffer is None else buffer
        self.playing = False

    def get_raw(self):
        return self.raw

    def play(self):
        self.playing = True

    def stop(self):
        self.playing = False


@pytest.fixture
def fake_pygame(monkeypatch):
    mixer = types.SimpleNamespace(Sound=FakeSound, get_init=lambda: (RATE, -16, 1))
    fake = types.SimpleNamespace(mixer=mixer, error=RuntimeError)
    monkeypatch.setattr(sound_bank, "pygame", fake)
    monkeypatch.setattr(mouth_screen, "pygame", fake)
    return fake


def make_bank(tmp_path, name, generate):
    folder = tmp_path / name
    folder.mkdir()
    (folder / "one.wav").write_bytes(b"x")
    return sound_bank.SoundBank(name, str(folder), mouth_tracks=generate)


def test_only_banks_that_generate_get_new_tracks_but_saved_ones_are_used(tmp_path, fake_pygame):
    on = make_bank(tmp_path, "speech", True)
    off = make_bank(tmp_path, "sfx", False)
    assert (tmp_path / "speech" / "one.mouth.json").exists()
    assert not (tmp_path / "sfx" / "one.mouth.json").exists()
    assert off.mouth_levels(off.files[0][2]) is None

    envelope.write(off.files[0][1], [0.5] * 10)
    again = sound_bank.SoundBank("sfx", str(tmp_path / "sfx"), mouth_tracks=False)
    assert again.mouth_levels(again.files[0][2]) == [0.5] * 10
    assert on.mouth_levels(on.files[0][2]) == [1.0] * 10


def test_writing_keeps_the_old_track_and_survives_a_sound_dated_in_the_future(tmp_path):
    audio = tmp_path / "a.wav"
    audio.write_bytes(b"x")
    future = time.time() + 3600
    os.utime(audio, (future, future))
    envelope.write(str(audio), [0.1])
    envelope.write(str(audio), [0.2])
    assert envelope.read_saved(str(audio)) == [0.2]
    assert json.loads((tmp_path / "a.mouth.json.bak").read_text()) == [0.1]


def test_replacing_a_sound_keeps_the_hand_edited_track_as_a_backup(tmp_path):
    audio = tmp_path / "a.wav"
    audio.write_bytes(b"x")
    envelope.write(str(audio), [0.7] * 4)
    later = time.time() + 100
    os.utime(audio, (later, later))
    assert envelope.for_sound(str(audio), FakeSound(buffer=tone(0.2)), (RATE, -16, 1)) == [1.0] * 4
    assert json.loads((tmp_path / "a.mouth.json.bak").read_text()) == [0.7] * 4


def test_editing_a_selection_and_undo():
    editor = TrackEditor([0.5, 0.5, 0.5], duration=0.25)
    assert editor.levels == [0.5, 0.5, 0.5, 0.0, 0.0] and not editor.dirty
    editor.move_to(1)
    editor.toggle_selection()
    editor.move_to(2)
    editor.nudge(0.7)
    assert editor.levels == [0.5, 1.0, 1.0, 0.0, 0.0] and editor.dirty
    editor.set_level(0.0)
    assert editor.undo() and editor.levels[1] == 1.0
    assert editor.undo() and not editor.dirty and not editor.undo()
    editor.move_to(99)
    assert editor.cursor == 4


def test_transport_plays_pauses_resumes_and_seeks():
    now = [100.0]
    made = []

    def make(raw):
        made.append(FakeSound(buffer=raw))
        return made[-1]

    transport = Transport(tone(2.0), RATE, 1, make, clock=lambda: now[0])
    transport.play()
    now[0] += 0.5
    assert transport.position() == pytest.approx(0.5)
    transport.pause()
    now[0] += 10
    assert transport.position() == pytest.approx(0.5) and not made[-1].playing
    transport.play()
    assert len(made[-1].raw) == int(1.5 * RATE) * 2     # only what is left
    transport.seek(0)
    assert transport.playing and len(made[-1].raw) == 4000 and not made[-2].playing
    now[0] += 5
    assert transport.position() == 2.0 and not transport.playing
    transport.play()                                    # play at the end starts over
    assert transport.position() == 0


class Audio:
    def __init__(self, banks):
        self.banks = banks
        self.bank_names = list(banks)

    def bank(self, name):
        return self.banks[name]

    def test_actions(self):
        return [MouthEditorAction(self)]


class Body:
    mouth_closed_angle, mouth_open_angle = 70, 180


class Player:
    sequence_names = []

    def __init__(self, components):
        self.components = components


@pytest.mark.asyncio
async def test_edit_a_sound_play_it_and_save(tmp_path, fake_pygame):
    bank = make_bank(tmp_path, "speech", True)
    bank.files[0][2].raw = tone(30)         # long enough to still be playing after a slow key press
    bank.set_mouth_levels(bank.files[0][2], envelope.from_sound(bank.files[0][2], (RATE, -16, 1)))
    app = TestApp(Player({"audio": Audio({"speech": bank}), "body": Body()}))
    async with app.run_test(size=(100, 45)) as pilot:
        await pilot.press("enter", "enter")             # audio -> Edit Mouth Movements
        await pilot.press("down", "enter")              # past the bank's line to one.wav
        screen = app.screen
        assert isinstance(screen, mouth_screen.MouthScreen)
        await pilot.press("right", "right", "3")
        assert screen.editor.levels[:4] == [1.0, 1.0, 0.3, 1.0]
        assert "103°" in str(screen.query_one("#readout").render())
        await pilot.press("space")
        assert screen.transport.playing
        await pilot.press("space", "r")
        assert not screen.transport.playing and screen.editor.cursor == 0
        await pilot.press("escape")                     # unsaved, so it warns first
        assert app.screen is screen
        await pilot.press("s", "escape")
        assert isinstance(app.screen, mouth_screen.SoundPicker)
    assert envelope.read_saved(bank.files[0][1])[2] == 0.3
    assert bank.mouth_levels(bank.files[0][2])[2] == 0.3


@pytest.mark.asyncio
async def test_turning_generation_on_saves_the_setting_and_makes_the_tracks(tmp_path, fake_pygame):
    bank = make_bank(tmp_path, "sfx", False)
    config = tmp_path / "config.yml"
    config.write_text("audio_player:\n  sound_banks:\n    sfx:\n")
    app = TestApp(Player({"audio": Audio({"sfx": bank})}), config_path=config)
    async with app.run_test() as pilot:
        await pilot.press("enter", "enter", "g")
        for _ in range(50):
            await pilot.pause(0.05)
            if (tmp_path / "sfx" / "one.mouth.json").exists():
                break
        assert bank.makes_mouth_tracks
    assert yaml.safe_load(config.read_text())["audio_player"]["sound_banks"] == {"sfx": {"mouth_tracks": True}}
    assert (tmp_path / "sfx" / "one.mouth.json").exists()


@pytest.mark.parametrize("height", [24, 30, 34, 50])
def test_the_face_keeps_its_height_and_the_layout_fits_the_terminal(height):
    jaw, rows, face = mouth_screen.layout_for(height)
    drawings = [mouth_screen.draw_mouth(level / 10, jaw, face).split("\n") for level in range(11)]
    assert len({len(d) for d in drawings}) == 1 and len({len(line) for d in drawings for line in d}) == 1
    # title, face, readout, graph + loudness + ruler, note, two lines of keys, footer and border
    assert 1 + len(drawings[0]) + 1 + rows + 2 + 1 + 2 + 3 <= height
