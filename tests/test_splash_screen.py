import pytest
from textual.widgets import RichLog, Static

from terminal_helper import LOGO
from tui import TestApp
from tui.splash_screen import SplashScreen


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


LOADED = "========\n     LOADING COMPONENTS\n========\n\nCreating component 'body'\n"


def lines_of(log):
    return [line.text.rstrip() for line in log.lines]


@pytest.mark.asyncio
async def test_the_splash_shows_the_logo_and_the_loading_output_until_a_key_is_pressed():
    app = TestApp(Player(), "v1.2", startup_output=LOADED)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause(0.1)
        assert isinstance(app.screen, SplashScreen)
        assert str(app.screen.query_one("#logo", Static).render()).strip() == LOGO.strip()
        assert "v1.2" in str(app.screen.query_one("#tagline", Static).render())
        shown = lines_of(app.screen.query_one("#loading", RichLog))
        assert "Components (2)" in shown and "    dispenser   TwoMotorCard" in shown
        assert "Creating component 'body'" not in shown        # the splash is a summary, not the loading output
        await pilot.press("x")
        await pilot.pause(0.1)
        assert not isinstance(app.screen, SplashScreen)
        # what loading printed is still in the main log
        assert "Creating component 'body'" in lines_of(app.query_one("#log", RichLog))


@pytest.mark.asyncio
async def test_escape_also_closes_the_splash():
    app = TestApp(Player(), "v", startup_output=LOADED)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause(0.1)
        await pilot.press("escape")
        await pilot.pause(0.1)
        assert not isinstance(app.screen, SplashScreen)


@pytest.mark.asyncio
async def test_without_startup_output_there_is_no_splash():
    app = TestApp(Player(), "v")
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause(0.1)
        assert not isinstance(app.screen, SplashScreen)


@pytest.mark.asyncio
async def test_scroll_keys_scroll_the_loading_output_and_do_not_close_the_splash():
    many = type("Many", (), {"sequence_names": [], "activators": [],
                             "components": {f"part{n}": GSBody() for n in range(100)}})
    app = TestApp(many(), "v", startup_output="x")
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause(0.1)
        log = app.screen.query_one("#loading", RichLog)
        bottom = log.scroll_y
        assert bottom > 0
        await pilot.press("up", "pageup", "home")
        assert isinstance(app.screen, SplashScreen) and log.scroll_y == 0
        await pilot.press("pagedown", "down", "end")
        assert isinstance(app.screen, SplashScreen) and log.scroll_y == bottom
        await pilot.press("enter")
        await pilot.pause(0.1)
        assert not isinstance(app.screen, SplashScreen)


def test_the_summary_is_short_and_says_what_was_loaded():
    from tui.splash_screen import summary_lines
    lines = summary_lines(Player())
    assert lines == [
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
