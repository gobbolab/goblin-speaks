import pytest
from textual.widgets import OptionList, RichLog

from test_actions import LipSyncAction
from tui import TestApp
from tui.lip_sync_screen import LipSyncPicker


class Bank:
    def __init__(self, files, makes):
        self.files, self.makes_mouth_tracks = files, makes

    def __len__(self):
        return len(self.files)

    def mouth_levels(self, sound):
        return None if sound == "plain" else [1.0]


class Audio:
    def __init__(self):
        self._banks = {
            "pre": Bank([("a.mp3", "/a", "sound"), ("b.flac", "/b", "plain")], True),
            "music": Bank([("song.mp3", "/s", "sound")], False),       # does not make mouth tracks
            "post": Bank([("c.wav", "/c", "sound")], True),
        }
        self.bank_names = list(self._banks)

    def bank(self, name):
        return self._banks[name]


class Body:
    def __init__(self, audio):
        self.audio, self.played = audio, []

    def test_actions(self):
        return [LipSyncAction("Lip-Sync", self.audio, lambda bank, file: print("played", bank, file) or self.played.append((bank, file)))]


class Player:
    sequence_names = []

    def __init__(self, body):
        self.components = {"body": body}


def prompts(app):
    return [str(app.screen.query_one("#title").render()),
            [str(app.screen.query_one("#sounds", OptionList).get_option_at_index(i).prompt)
             for i in range(app.screen.query_one("#sounds", OptionList).option_count)]]


async def open_picker(pilot, app):
    await pilot.pause(0.1)
    await pilot.press("right", "enter")
    await pilot.pause(0.1)
    assert isinstance(app.screen, LipSyncPicker)


@pytest.mark.asyncio
async def test_it_lists_only_banks_that_make_mouth_tracks_then_their_sounds():
    body = Body(Audio())
    app = TestApp(Player(body), "v")
    async with app.run_test(size=(100, 30)) as pilot:
        await open_picker(pilot, app)
        title, rows = prompts(app)
        assert "choose a sound bank" in title
        assert [r.split()[0] for r in rows] == ["pre", "post"]       # not "music"
        await pilot.press("enter")                                    # into 'pre'
        title, rows = prompts(app)
        assert title.endswith("pre") and len(rows) == 2
        assert "a.mp3" in rows[0] and "track" in rows[0] and "no track" in rows[1]
        await pilot.press("escape")                                   # back to the banks, not closed
        assert isinstance(app.screen, LipSyncPicker) and "choose a sound bank" in prompts(app)[0]
        await pilot.press("escape")
        await pilot.pause(0.1)
        assert not isinstance(app.screen, LipSyncPicker)
        assert body.played == []


@pytest.mark.asyncio
async def test_choosing_a_sound_plays_it_and_logs_it():
    body = Body(Audio())
    app = TestApp(Player(body), "v")
    async with app.run_test(size=(100, 30)) as pilot:
        await open_picker(pilot, app)
        await pilot.press("down", "enter", "enter")                   # bank 'post', its only sound
        await pilot.pause(0.3)
        assert not isinstance(app.screen, LipSyncPicker)
        assert body.played == [("post", "c.wav")]
        log = "\n".join(line.text for line in app.query_one("#log", RichLog).lines)
        assert "> Lip-Sync: post / c.wav" in log and "< Lip-Sync: post / c.wav finished" in log


@pytest.mark.asyncio
async def test_going_back_keeps_the_bank_highlighted_and_no_banks_says_why():
    audio = Audio()
    body = Body(audio)
    app = TestApp(Player(body), "v")
    async with app.run_test(size=(100, 30)) as pilot:
        await open_picker(pilot, app)
        await pilot.press("down", "enter", "escape")
        assert app.screen.query_one("#sounds", OptionList).highlighted == 1
        await pilot.press("q")
        await pilot.pause(0.1)
        for bank in audio._banks.values():
            bank.makes_mouth_tracks = False
        await pilot.press("enter")
        await pilot.pause(0.1)
        assert isinstance(app.screen, LipSyncPicker)
        assert "No sound bank makes mouth tracks" in str(app.screen.query_one("#message").render())
