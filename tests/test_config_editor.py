import pytest
import yaml

from config_file import ConfigFile, ConfigWriteError, check_type, parse_value, show_value
from dispenser import two_motor_card as module
from tui import TestApp
from tui.config_editor import ConfigEditor

SAMPLE = """# my machine
components:
  card_dispenser:
    type: dispenser
    class: two_motor_card
    pick_after_mm: 15
  other:
    type: dispenser
    class: single_stepper
"""


@pytest.fixture
def path(tmp_path):
    p = tmp_path / "config.yml"
    p.write_text(SAMPLE)
    return p


def test_set_save_keeps_other_components_and_makes_backup(path):
    f = ConfigFile(path)
    f.set("components.card_dispenser", "pick_after_mm", 20)
    f.set("components.card_dispenser", "pick_pins", [1, 2, 3, 4])
    assert f.dirty
    backup = f.save()
    assert not f.dirty
    saved = yaml.safe_load(path.read_text())
    assert saved["components"]["card_dispenser"]["pick_after_mm"] == 20
    assert saved["components"]["card_dispenser"]["pick_pins"] == [1, 2, 3, 4]
    assert saved["components"]["card_dispenser"]["class"] == "two_motor_card"
    assert saved["components"]["other"]["class"] == "single_stepper"
    assert backup.read_text() == SAMPLE


def test_unset_and_missing_sections(path):
    f = ConfigFile(path)
    f.unset("components.card_dispenser", "pick_after_mm")
    assert "pick_after_mm" not in f.values("components.card_dispenser")
    f.set("audio_player", "sounds_dir", "/x")      # creates a missing section
    assert f.values("audio_player") == {"sounds_dir": "/x"}


def test_unwritable_file_gives_a_clear_error(path, monkeypatch):
    f = ConfigFile(path)
    def refuse(*args, **kwargs):
        raise PermissionError
    monkeypatch.setattr("builtins.open", refuse)
    with pytest.raises(ConfigWriteError, match="sudo chown"):
        f.save()


def test_value_parsing_and_type_checks():
    assert parse_value("12") == 12 and parse_value("0.5") == 0.5
    assert parse_value("true") is True and parse_value("[1, 2]") == [1, 2]
    assert check_type(12, 15) is None and check_type(12, 1.5) is None
    assert check_type(12, True) and check_type(12, "x")
    assert check_type(False, 1) and check_type([1], 5) and check_type("a", 5)
    assert check_type(None, "anything") is None
    assert show_value([1, 2]) == "[1, 2]" and show_value(5) == "5" and show_value("hi") == "hi"


class FakePlayer:
    sequence_names = []

    def __init__(self, components):
        self.components = components


class Thing:
    def config_fields(self):
        return [("size", 5, "How big"), ("pins", [1, 2], "Pins")]


def row_value(editor, key):
    return str(editor.query_one("#table").get_row(key)[1])


@pytest.mark.asyncio
async def test_editor_changes_saves_and_resets(path):
    text = path.read_text().replace("card_dispenser", "thing")
    path.write_text(text)
    app = TestApp(FakePlayer({"thing": Thing()}), config_path=path)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.press("enter", "enter")                 # thing -> actions -> Edit Config (only action)
        await pilot.pause(0.2)
        editor = app.screen
        assert isinstance(editor, ConfigEditor)
        assert row_value(editor, "size") == "5  (default)"  # default shown

        await pilot.press("enter")                          # edit size
        editor.query_one("Input").value = "8"
        await pilot.press("enter")
        assert row_value(editor, "size") == "8"

        editor.query_one("DataTable").move_cursor(row=1)
        await pilot.press("enter")
        editor.query_one("Input").value = "7"               # a number where a list is expected
        await pilot.press("enter")
        assert row_value(editor, "pins") == "[1, 2]  (default)"   # refused

        await pilot.press("escape")                          # cancel the prompt
        await pilot.press("s")
        await pilot.pause(0.2)
        saved = yaml.safe_load(path.read_text())
        assert saved["components"]["thing"]["size"] == 8
        assert saved["components"]["thing"]["class"] == "two_motor_card"

        editor.query_one("DataTable").move_cursor(row=0)
        await pilot.press("d", "s")
        await pilot.pause(0.2)
        assert "size" not in yaml.safe_load(path.read_text())["components"]["thing"]
        await pilot.press("escape")
        await pilot.pause(0.2)
        assert not isinstance(app.screen, ConfigEditor)


@pytest.mark.asyncio
async def test_unsaved_changes_need_a_second_escape(path):
    path.write_text(path.read_text().replace("card_dispenser", "thing"))
    app = TestApp(FakePlayer({"thing": Thing()}), config_path=path)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.press("enter", "enter")
        await pilot.pause(0.2)
        editor = app.screen
        editor.file.set("components.thing", "size", 9)
        await pilot.press("escape")
        assert isinstance(app.screen, ConfigEditor)
        await pilot.press("escape")
        await pilot.pause(0.2)
        assert not isinstance(app.screen, ConfigEditor)
        assert yaml.safe_load(path.read_text())["components"]["thing"].get("size") is None


class Reloadable(Thing):
    def __init__(self, size):
        self.size = size

    def config_fields(self):
        return [("size", 5, "How big")]


@pytest.mark.asyncio
async def test_saving_reloads_the_components(path):
    path.write_text(path.read_text().replace("card_dispenser", "thing"))
    calls = []

    def reloader(old):
        calls.append(old)
        size = yaml.safe_load(path.read_text())["components"]["thing"].get("size", 5)
        return FakePlayer({"thing": Reloadable(size)})

    first = FakePlayer({"thing": Reloadable(5)})
    app = TestApp(first, config_path=path, reloader=reloader)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.press("enter", "enter")
        await pilot.pause(0.2)
        editor = app.screen
        editor.file.set("components.thing", "size", 8)
        await pilot.press("s")
        for _ in range(60):
            await pilot.pause(0.05)
            if app.player is not first:
                break
        assert calls == [first]
        assert app.player.components["thing"].size == 8
        assert not app._reloading


@pytest.mark.asyncio
async def test_failed_reload_restores_the_previous_config(path):
    path.write_text(path.read_text().replace("card_dispenser", "thing"))
    before = path.read_text()

    import sys
    in_flight = []

    def reloader(old):
        in_flight.append(sys.exc_info()[0])      # an exception being handled keeps a failed load's parts alive
        if yaml.safe_load(path.read_text())["components"]["thing"].get("size") == 99:
            raise ValueError("size 99 is impossible")
        return FakePlayer({"thing": Reloadable(5)})

    first = FakePlayer({"thing": Reloadable(5)})
    app = TestApp(first, config_path=path, reloader=reloader)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.press("enter", "enter")
        await pilot.pause(0.2)
        app.screen.file.set("components.thing", "size", 99)
        await pilot.press("s")
        for _ in range(60):
            await pilot.pause(0.05)
            if app.player is not first:
                break
        assert app.player is not first                       # rebuilt from the restored file
        assert in_flight == [None, None]                     # both tries, and the restore not inside an `except`
        assert yaml.safe_load(path.read_text()) == yaml.safe_load(before)


@pytest.mark.asyncio
async def test_a_config_file_that_is_not_yaml_is_a_log_line_not_a_crash(path):
    path.write_text("components: [unclosed\n  - : :\n")
    app = TestApp(FakePlayer({"thing": Thing()}), config_path=path)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.press("enter", "enter")
        await pilot.pause(0.2)
        assert not isinstance(app.screen, ConfigEditor)
        log = "\n".join(line.text for line in app.query_one("#log").lines)
        assert "Could not open the settings" in log


class Limited(Thing):
    def config_limits(self):
        return {"size": (0, 10, True)}


@pytest.mark.asyncio
async def test_the_editor_refuses_a_value_outside_its_limits(path):
    text = path.read_text().replace("card_dispenser", "thing")
    path.write_text(text)
    app = TestApp(FakePlayer({"thing": Limited()}), config_path=path)
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.press("enter", "enter")
        await pilot.pause(0.2)
        editor = app.screen
        await pilot.press("enter")
        editor.query_one("Input").value = "99"
        await pilot.press("enter")
        assert row_value(editor, "size") == "5  (default)"      # refused, not stored
        editor.query_one("Input").value = "7"
        await pilot.press("enter")
        assert row_value(editor, "size") == "7"
