import pytest
from textual.widgets import RichLog, Static

from terminal_helper import LOGO
from tui import TestApp
from tui.splash_screen import SplashScreen


class Player:
    sequence_names = []
    components = {}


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
        assert "Creating component 'body'" in lines_of(app.screen.query_one("#loading", RichLog))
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
