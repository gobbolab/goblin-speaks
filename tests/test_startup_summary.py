import pytest
from textual.widgets import RichLog

from terminal_helper import LOGO
from tui import TestApp
from tui.startup_summary import startup_lines, summary_lines


class Bank:
    def __init__(self, count, makes):
        self.count, self.makes_mouth_tracks = count, makes

    def __len__(self):
        return self.count


class Audio:
    bank_names = ["pre_fortune", "music"]

    def bank(self, name):
        return {"pre_fortune": Bank(4, True), "music": Bank(2, False)}[name]


class TwoMotorCard: pass
class GSBody: pass
class GPIOZeroButton: pass


class Player:
    sequence_names = ["deal"]
    components = {"dispenser": TwoMotorCard(), "body": GSBody(), "audio": Audio()}
    activators = [GPIOZeroButton()]


SUMMARY = [
    "Components (2)",
    "    dispenser   TwoMotorCard",
    "    body   GSBody",
    "",
    "Sounds: 6 files in 2 banks",
    "    pre_fortune   4 files, mouth tracks on",
    "    music   2 files, mouth tracks off",
    "",
    "Activators: GPIOZeroButton",
    "Sequences: deal",
]


def lines_of(app):
    return [line.text.rstrip() for line in app.query_one("#log", RichLog).lines]


def test_the_summary_is_short_and_says_what_was_loaded():
    assert summary_lines(Player()) == SUMMARY


def test_the_opening_lines_start_with_the_logo_and_only_keep_loading_problems():
    loading = "Loading sounds from /x...\n  Loaded: a.mp3\n  Error loading b.mp3: bad header\nCreating component 'body'\n"
    lines = startup_lines(Player(), "v1.2", loading)
    assert lines[:len(LOGO.strip("\n").splitlines())] == LOGO.strip("\n").splitlines()
    assert "Penny Arcade Framework - v1.2" in lines[8].strip() or any("v1.2" in l for l in lines[:12])
    assert lines[lines.index("Components (2)"):][:len(SUMMARY)] == SUMMARY
    assert lines[-2:] == ["While loading:", "    Error loading b.mp3: bad header"]
    assert "Loaded: a.mp3" not in "".join(lines)
    assert "While loading:" not in startup_lines(Player(), "v", "Loaded: a.mp3\n")


@pytest.mark.asyncio
async def test_the_log_opens_with_the_logo_and_the_summary_and_page_keys_scroll_it():
    app = TestApp(Player(), "v1.2", startup_output="")
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause(0.2)
        shown = lines_of(app)
        assert shown[1].strip() == LOGO.strip("\n").splitlines()[1].strip()
        assert "Components (2)" in shown
        assert app.query_one("#log", RichLog).scroll_y == 0           # opened on the logo
        await pilot.press("]")
        await pilot.pause(0.1)
        assert app.query_one("#log", RichLog).scroll_y > 0
        await pilot.press("[")
        await pilot.pause(0.1)
        assert app.query_one("#log", RichLog).scroll_y == 0


@pytest.mark.asyncio
async def test_without_startup_output_the_log_starts_empty():
    app = TestApp(Player(), "v")
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause(0.1)
        assert lines_of(app) == []
