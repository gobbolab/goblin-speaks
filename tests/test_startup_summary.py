import pytest
from textual.widgets import RichLog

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
    components = {"dispenser": TwoMotorCard(), "body": GSBody()}
    audio = Audio()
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


def test_the_opening_lines_have_the_version_and_only_keep_loading_problems():
    loading = "Loading sounds from /x...\n  Loaded: a.mp3\n  Error loading b.mp3: bad header\nCreating component 'body'\n"
    lines = startup_lines(Player(), "v1.2", loading)
    assert "v1.2" in lines[0]
    assert lines[lines.index("Components (2)"):][:len(SUMMARY)] == SUMMARY
    assert lines[-2:] == ["While loading:", "    Error loading b.mp3: bad header"]
    assert "Loaded: a.mp3" not in "".join(lines)
    assert "While loading:" not in startup_lines(Player(), "v", "Loaded: a.mp3\n")


@pytest.mark.asyncio
async def test_the_log_opens_with_the_summary_and_page_keys_scroll_it():
    app = TestApp(Player(), "v1.2", startup_output="")
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause(0.2)
        shown = lines_of(app)
        assert "v1.2" in shown[0]
        assert "Components (2)" in shown
        log = app.query_one("#log", RichLog)
        bottom = log.scroll_y
        assert bottom > 0                                  # the summary is taller than the log
        await pilot.press("[")
        await pilot.pause(0.1)
        assert log.scroll_y < bottom
        await pilot.press("]")
        await pilot.pause(0.1)
        assert log.scroll_y == bottom
        await pilot.press("tab", "tab")                    # components -> actions -> log
        await pilot.press("up")
        await pilot.pause(0.1)
        assert log.has_focus and log.scroll_y < bottom


@pytest.mark.asyncio
async def test_without_startup_output_the_log_starts_empty():
    app = TestApp(Player(), "v")
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause(0.1)
        assert lines_of(app) == []


@pytest.mark.asyncio
async def test_app_keys_do_nothing_behind_an_open_editor():
    from tui.config_editor import ConfigEditor
    app = TestApp(Player(), "v", startup_output="")
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause(0.1)
        app.push_screen(ConfigEditor("card_dispenser", "components.card_dispenser", [("pin", 1, "A pin")], None))
        await pilot.pause(0.1)
        before = app.query_one("#components").has_focus
        await pilot.press("tab")
        await pilot.press("q")
        await pilot.pause(0.1)
        assert app.query_one("#components").has_focus == before
        assert app.is_running and len(app.screen_stack) == 2
