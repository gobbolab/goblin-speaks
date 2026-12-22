import time

import pytest

from test_actions import Action, actions_for
from tui import TestApp


class FakePlayer:
    sequence_names = ["fortune"]

    def __init__(self, components):
        self.components = components
        self.audio = components.pop("audio", None)
        self.played = []

    def play(self, name):
        self.played.append(name)
        print(f"played {name}")


class Thing:
    def status(self):
        return "beam clear"

    def test_actions(self):
        def spin(stop):
            while not stop.is_set():
                time.sleep(0.01)
            print("spin stopped")
        return [Action("Say hi", lambda: print("hi there")), Action("Spin", spin, stoppable=True)]


class Plain:
    def test(self):
        pass


def log_text(app):
    return "\n".join(line.text for line in app.query_one("#log").lines)


async def settle(pilot, until, tries=100):
    for _ in range(tries):
        await pilot.pause(0.05)
        if until():
            return
    raise AssertionError("timed out")


def test_plain_test_becomes_one_interactive_action():
    [action] = actions_for(Plain())
    assert action.interactive and action.label == "Run test"


def test_component_without_tests_is_skipped():
    assert actions_for(object()) == []


@pytest.mark.asyncio
async def test_run_action_shows_output_and_status():
    app = TestApp(FakePlayer({"thing": Thing()}))
    async with app.run_test() as pilot:
        await pilot.press("down", "enter", "enter")      # thing -> actions -> Say hi
        await settle(pilot, lambda: "hi there" in log_text(app))
        assert "beam clear" in str(app.query_one("#status").render())


@pytest.mark.asyncio
async def test_sequence_plays_from_first_entry():
    player = FakePlayer({"thing": Thing()})
    app = TestApp(player)
    async with app.run_test() as pilot:
        await pilot.press("enter", "enter")              # Sequences -> Play fortune
        await settle(pilot, lambda: "played fortune" in log_text(app))
        assert player.played == ["fortune"]


@pytest.mark.asyncio
async def test_stoppable_action_toggles_and_escape_stops():
    app = TestApp(FakePlayer({"thing": Thing()}))
    async with app.run_test() as pilot:
        await pilot.press("down", "enter", "down", "enter")    # start Spin
        await settle(pilot, lambda: app._current is not None)
        await pilot.press("enter")                              # Enter again stops it
        await settle(pilot, lambda: app._current is None)
        assert "spin stopped" in log_text(app)

        await pilot.press("enter")
        await settle(pilot, lambda: app._current is not None)
        await pilot.press("escape")
        await settle(pilot, lambda: app._current is None)


@pytest.mark.asyncio
async def test_second_action_while_busy_is_refused():
    app = TestApp(FakePlayer({"thing": Thing()}))
    async with app.run_test() as pilot:
        await pilot.press("down", "enter", "down", "enter")    # Spin running
        await settle(pilot, lambda: app._current is not None)
        await pilot.press("up", "enter")                        # Say hi
        await settle(pilot, lambda: "Busy with 'Spin'" in log_text(app))
        await pilot.press("escape")
        await settle(pilot, lambda: app._current is None)


@pytest.mark.asyncio
async def test_bytes_written_to_stdout_do_not_crash_the_log():
    import types
    app = TestApp(FakePlayer({"thing": Thing()}))
    async with app.run_test() as pilot:
        app.on_print(types.SimpleNamespace(text=b"from bytes\n"))
        await settle(pilot, lambda: "from bytes" in log_text(app))


def test_a_component_can_ask_for_its_peers_and_others_are_unaffected():
    class Wants:
        def test_actions(self, components=None):
            return [Action(f"sees {sorted(components)}", lambda: None)]

    peers = {"a": Wants(), "b": Thing()}
    assert [a.label for a in actions_for(peers["a"], peers)] == ["sees ['a', 'b']"]
    assert [a.label for a in actions_for(peers["b"], peers)] == ["Say hi", "Spin"]      # no components argument


@pytest.mark.asyncio
async def test_the_screen_hands_components_to_those_that_ask():
    class Wants:
        def test_actions(self, components=None):
            return [Action(f"peers: {','.join(components)}", lambda: None)]

    app = TestApp(FakePlayer({"first": Wants(), "second": Thing()}), "v")
    assert [a.label for a in app._entries[1][2]][0] == "peers: first,second"


def test_the_screen_asks_the_terminal_not_to_report_focus():
    from textual.drivers.linux_driver import LinuxDriver
    driver = TestApp(FakePlayer({}), "v").driver_class
    assert issubclass(driver, LinuxDriver) and driver.__name__ == "NoFocusReports"


@pytest.mark.asyncio
async def test_escape_also_silences_the_audio_player():
    class Audio:
        stops = 0

        def stop(self):
            self.stops += 1

    audio = Audio()
    app = TestApp(FakePlayer({"thing": Thing(), "audio": audio}), "v")
    async with app.run_test(size=(100, 30)) as pilot:
        await pilot.pause(0.1)
        await pilot.press("escape")                 # nothing is running: it still stops the sound
        assert audio.stops == 1


@pytest.mark.asyncio
async def test_hardware_actions_wait_while_a_sequence_plays():
    player = FakePlayer({"thing": Thing()})
    player.running = "fortune"
    app = TestApp(player)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.press("down", "enter")             # thing -> its actions
        await pilot.press("enter")                     # Say hi
        await pilot.pause(0.2)
        log = "\n".join(line.text for line in app.query_one("#log").lines)
        assert "is playing" in log and "hi there" not in log
        player.running = None
        await pilot.press("enter")
        await pilot.pause(0.2)
        assert "hi there" in "\n".join(line.text for line in app.query_one("#log").lines)
