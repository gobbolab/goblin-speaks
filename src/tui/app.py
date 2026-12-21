"""Full-screen test console: components on the left, their actions on the right, a live log below."""
import gc
import shutil
import threading
import time

from textual import events
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.css.query import NoMatches
from textual.containers import Horizontal, Vertical
from textual.widgets import Footer, Header, OptionList, RichLog, Static
from textual.widgets.option_list import Option

import config as config_module
from test_actions import Action, AdjustAction, BrowseSoundsAction, LipSyncAction, MouthEditorAction, actions_for, status_of
from .config_editor import ConfigEditor
from .lip_sync_screen import LipSyncPicker
from .mouth_screen import SoundPicker
from config_file import ConfigFile, ConfigWriteError
from .servo_screen import ServoJog, ServoScreen
from .startup_summary import startup_lines

SEQUENCES = "Sequences"
CONFIG_ENTRY = {'audio': 'audio_player'}      # components whose settings are not under components.<name>


class SequenceAction(Action):
    """Plays a configured sequence; it may be chosen while another one plays, and says it was ignored."""


class ConfigAction(Action):
    """Opens the settings editor instead of running a function."""

    def __init__(self, name, prefix, fields, limits=None):
        super().__init__("Edit Config", lambda: None)
        self.name, self.prefix, self.fields, self.limits = name, prefix, fields, limits or {}


class TestApp(App):
    __test__ = False        # not a test class, whatever pytest makes of the name
    TITLE = "Goblin Speaks"
    CSS = """
    #main { height: 1fr; }
    #components { width: 30; border: round $primary; }
    #right { width: 1fr; }
    #actions { height: 1fr; border: round $primary; }
    #status { height: 3; border: round $secondary; padding: 0 1; }
    #log { height: 12; border: round $secondary; }
    OptionList:focus, RichLog:focus { border: round $accent; }
    """
    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("escape", "stop", "Stop"),
        Binding("left", "pane('components')", "Components"),
        Binding("right", "pane('actions')", "Actions"),
        Binding("tab", "next_pane", "Next pane", show=False),
        Binding("[", "scroll_log('up')", "Log up"),        # work from any pane; with the log focused
        Binding("]", "scroll_log('down')", "Log down"),    # the arrows and Page Up/Down scroll it too
    ]

    def get_driver_class(self):
        """The normal terminal driver, except that it asks the terminal not to send focus in/out reports.
        Nothing here needs them, and after a dropped connection they would type into the terminal."""
        driver = super().get_driver_class()
        try:
            from textual.drivers.linux_driver import LinuxDriver
        except ImportError:
            return driver
        if not issubclass(driver, LinuxDriver):
            return driver

        class NoFocusReports(driver):
            def start_application_mode(self):
                result = super().start_application_mode()
                self.write("\x1b[?1004l")
                self.flush()
                return result
        return NoFocusReports

    def __init__(self, player, version="", config_path=None, reloader=None, startup_output=None):
        super().__init__()
        self.version = version
        self._startup_output = startup_output   # what was printed while loading; None means the log starts empty
        self.config_path = config_path
        self._reloader = reloader        # reloader(old_player) -> new player, rebuilt from the saved config
        self._reloading = False
        self.player = player
        self.sub_title = version
        self._entries = self._build_entries()    # [(label, component or None, [Action])]
        self._current = None                      # running Action
        self._stop = threading.Event()

    def _build_entries(self):
        entries = []
        if self.player.sequence_names:
            plays = [SequenceAction(f"Play {name}", lambda n=name: self.player.play(n))
                     for name in self.player.sequence_names]
            entries.append((SEQUENCES, None, plays))
        for name, component in self.player.components.items():
            actions = actions_for(component, self.player.components)
            fields = getattr(component, 'config_fields', lambda: [])()
            prefix = CONFIG_ENTRY.get(name, f"components.{name}")
            limits = getattr(component, 'config_limits', lambda: {})()
            actions.append(ConfigAction(name, prefix, fields, limits))
            entries.append((name, component, actions))
        return entries

    def _find(self, selector, widget_type=None):
        """Look up a widget on the main screen, even while the settings editor is on top."""
        return self.screen_stack[0].query_one(selector, widget_type) if widget_type else \
            self.screen_stack[0].query_one(selector)

    # ----- layout -----

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="main"):
            yield OptionList(*[Option(label) for label, _, _ in self._entries], id="components")
            with Vertical(id="right"):
                yield OptionList(id="actions")
                yield Static("", id="status")
        yield RichLog(id="log", wrap=True, markup=False, max_lines=2000)
        yield Footer()

    def on_mount(self):
        self._find("#components", OptionList).border_title = "Components"
        self._find("#actions", OptionList).border_title = "Actions"
        self._find("#status", Static).border_title = "Status"
        self._find("#log", RichLog).border_title = "Log"
        self.begin_capture_print(self, stdout=True, stderr=True)    # components print; show it in the log
        components = self._find("#components", OptionList)
        components.focus()
        if self._entries:
            components.highlighted = 0
        self.set_interval(0.5, self._refresh_status)
        if self._startup_output is not None:
            log = self._find("#log", RichLog)
            for line in startup_lines(self.player, self.version, self._startup_output):
                log.write(line)

    def on_print(self, event: events.Print):
        text = event.text
        if isinstance(text, (bytes, bytearray)):    # some libraries write bytes to stdout
            text = bytes(text).decode(errors="replace")
        text = text.rstrip("\n")
        if text.strip():
            self._write(text)

    def _write(self, text):
        self._find("#log", RichLog).write(text)

    # ----- selection -----

    @property
    def _entry(self):
        highlighted = self._find("#components", OptionList).highlighted
        return self._entries[highlighted] if highlighted is not None else None

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted):
        if event.option_list.id == "components":
            self._show_actions()

    def _show_actions(self):
        actions = self._find("#actions", OptionList)
        actions.clear_options()
        entry = self._entry
        if entry:
            for action in entry[2]:
                actions.add_option(Option(self._label(action)))
            actions.highlighted = 0
        self._refresh_status()

    def _label(self, action):
        if action is self._current:
            return f"■ {action.label}  (Enter or Esc stops)" if action.stoppable \
                else f"… {action.label}"
        return action.label

    def _refresh_actions(self):
        actions = self._find("#actions", OptionList)
        entry = self._entry
        if not entry:
            return
        selected = actions.highlighted
        for index, action in enumerate(entry[2]):
            actions.replace_option_prompt_at_index(index, self._label(action))
        actions.highlighted = selected

    def _refresh_status(self):
        try:
            entry = self._entry
            text = status_of(entry[1]) if entry and entry[1] is not None else ""
            self._find("#status", Static).update(text or "-")
        except NoMatches:       # the timer can fire while the screen is being built or torn down
            pass

    # ----- running -----

    def on_option_list_option_selected(self, event: OptionList.OptionSelected):
        if event.option_list.id == "components":
            self._find("#actions", OptionList).focus()
            return
        entry = self._entry
        if entry:
            self._activate(entry[2][event.option_index])

    def _activate(self, action):
        if self._reloading:
            self._write("Reloading the configuration; try again in a moment.")
            return
        if isinstance(action, ConfigAction):
            try:
                editor = ConfigEditor(action.name, action.prefix, action.fields, self.config_path, action.limits)
            except Exception as error:      # most likely a config file that is not valid YAML
                self._write(f"Could not open the settings: {type(error).__name__}: {error}")
                return
            self.push_screen(editor)
            return

        if self._current is not None:
            if action is self._current and action.stoppable:
                self.action_stop()
            else:
                self._write(f"Busy with '{self._current.label}'. Press Esc to stop it first.")
            return

        if isinstance(action, MouthEditorAction):       # edits a file and plays a sound; moves no hardware
            self.push_screen(SoundPicker(action.audio, self._mouth_angles(), self.config_path))
            return

        playing = getattr(self.player, 'running', None)
        if playing and not isinstance(action, (SequenceAction, MouthEditorAction)):
            self._write(f"The sequence '{playing}' is playing, and this would move the same hardware. "
                        "Wait for it to end.")
            return

        if isinstance(action, LipSyncAction):
            browsing = isinstance(action, BrowseSoundsAction)
            self.push_screen(LipSyncPicker(action.audio, lambda bank, file: self._lip_sync_chosen(action, (bank, file)),
                                           lip_sync=not browsing))
            return

        if isinstance(action, AdjustAction):
            try:
                jog = ServoJog(action.servo, action.base_angle, action.marks)
            except Exception as error:      # reading the servo's angle talks to the board
                self._write(f"Could not reach the servo: {type(error).__name__}: {error}")
                return
            component = self._entry[0]
            self.push_screen(ServoScreen(action.title, jog, action.channel, action.channel_key),
                             lambda result: self._adjusted(action, component, result))
            return

        if action.interactive:
            self._write(f"> {action.label}  (the screen is suspended; follow the prompts)")
            with self.suspend():
                try:
                    action.func()
                except (KeyboardInterrupt, EOFError):
                    print("\nStopped.")
                except Exception as error:
                    print(f"Error: {type(error).__name__}: {error}")
            self._write(f"< {action.label} finished")
            return

        self._write(f"> {action.label}")
        self._current = action
        self._stop = threading.Event()
        self._refresh_actions()
        self.run_worker(lambda: self._work(action, self._stop), thread=True)

    def _on_main_screen(self):
        """App-level keys act only on the main screen, not behind an editor that is open on top of it."""
        return len(self.screen_stack) == 1

    def action_scroll_log(self, direction):
        if not self._on_main_screen():
            return
        log = self._find("#log", RichLog)
        log.scroll_page_up(animate=False) if direction == "up" else log.scroll_page_down(animate=False)

    def _lip_sync_chosen(self, action, choice):
        """A sound was picked: play it as an ordinary action, so it shows in the log and Esc stops it."""
        if choice is None:
            return
        bank, file = choice
        label = "Play" if isinstance(action, BrowseSoundsAction) else "Lip-Sync"
        self._activate(Action(f"{label}: {bank} / {file}", lambda: action.play(bank, file)))

    def _mouth_angles(self):
        """(closed, open) of the first component with a mouth, so the editor can show degrees, else None."""
        for component in self.player.components.values():
            if hasattr(component, 'mouth_closed_angle'):
                return component.mouth_closed_angle, component.mouth_open_angle
        return None

    def _adjusted(self, action, component, result):
        """The servo screen closed: save the marked angles to the config, or say they were not saved."""
        marked = (result or {}).get("marked") or {}
        if not marked:
            self._write(f"< {action.label}: nothing marked, nothing to change.")
            return
        lines = [f"    {key}: {marked[key]}      (the config had {current})"
                 for _, _, key, current in action.marks if key in marked]
        if not result.get("save"):
            self._write(f"< {action.label}. Not saved:")
            for line in lines:
                self._write(line)
            return
        prefix = CONFIG_ENTRY.get(component, f"components.{component}")
        try:
            file = ConfigFile(self.config_path)
            for key, value in marked.items():
                file.set(prefix, key, value)
            backup = file.save()
        except ConfigWriteError as error:
            self._write(f"< {action.label}. Could not save: {error}")
            for line in lines:
                self._write(line)
            return
        except Exception as error:      # e.g. a config file that is not valid YAML
            self._write(f"< {action.label}. Could not save: {type(error).__name__}: {error}")
            return
        self._write(f"< {action.label}. Saved to the config under {prefix}:")
        for line in lines:
            self._write(line)
        if backup:
            self._write(f"Previous file kept as {backup}. The servo stays where you left it.")
        self.config_saved(backup)       # reload the components with the new angles

    def _work(self, action, stop):
        try:
            action.func(stop) if action.stoppable else action.func()
        except Exception as error:      # a failing component must not take the screen down
            print(f"Error: {type(error).__name__}: {error}")
        finally:
            self.call_from_thread(self._finished, action)

    def _finished(self, action):
        self._write(f"< {action.label} finished")
        self._current = None
        self._refresh_actions()
        self._refresh_status()

    # ----- reload after a settings change -----

    def config_saved(self, backup):
        """Called by the settings editor after a save: rebuild the components from the new file."""
        if self._reloader is None or self._reloading:
            return
        self._reloading = True
        self._write("Settings saved. Reloading the components...")
        self.run_worker(lambda: self._reload(backup), thread=True)

    def _reload(self, backup):
        player = None
        try:
            if self._current is not None:
                self._stop.set()
                for _ in range(100):            # wait up to 10 s for the running action to end
                    if self._current is None:
                        break
                    time.sleep(0.1)
            player, failure = self._try_reload()
            if player is None:
                print(f"Reload failed: {failure}")
                if backup:
                    player = self._restore(backup)
        finally:
            self.call_from_thread(self._reloaded, player)

    def _try_reload(self):
        """(new player, None), or (None, what went wrong). Never raises, so that nothing from a failed
        attempt is kept alive by an exception in flight: the restore must find its pins free."""
        try:
            return self._reloader(self.player), None
        except Exception as error:
            return None, f"{type(error).__name__}: {error}"

    def _restore(self, backup):
        try:
            shutil.copy2(backup, self.config_path or config_module.CONFIG_PATH)
        except OSError as error:
            print(f"Could not put the previous config back: {error}")
            return None
        print("Restoring the previous config and reloading it...")
        gc.collect()        # anything half-built by the failed attempt gives its pins up
        player, failure = self._try_reload()
        print("Back on the previous config. The change was not applied." if player
              else f"Reload failed again: {failure}")
        return player

    def _reloaded(self, player):
        self._reloading = False
        if player is None:
            self._write("Nothing is loaded. Quit with q, fix the config file and start the menu again.")
            return
        self.player = player
        selected = self._entry[0] if self._entry else None
        self._entries = self._build_entries()
        components = self._find("#components", OptionList)
        components.clear_options()
        for label, _, _ in self._entries:
            components.add_option(Option(label))
        names = [label for label, _, _ in self._entries]
        components.highlighted = names.index(selected) if selected in names else 0
        self._write("Reloaded. The new settings are in use.")

    # ----- keys -----

    def stop_running(self):
        """Ask a running test to end. Safe to call from a signal handler."""
        self._stop.set()

    def _silence(self):
        """Esc also stops the sound that is playing."""
        stop = getattr(self.player.components.get('audio'), 'stop', None)
        if stop is not None:
            stop()

    def action_stop(self):
        self._silence()
        if self._current is None:
            return
        if self._current.stoppable:
            self._write("Stopping...")
            self._stop.set()
        else:
            self._write(f"'{self._current.label}' cannot be interrupted; it will finish on its own.")

    def action_pane(self, name):
        if not self._on_main_screen():
            return
        self._find(f"#{name}").focus()

    def action_next_pane(self):
        if not self._on_main_screen():
            return
        order = ["components", "actions", "log"]
        current = next((n for n in order if self._find(f"#{n}").has_focus), "log")
        self.action_pane(order[(order.index(current) + 1) % len(order)])

    async def action_quit(self):
        if not self._on_main_screen():      # q inside an editor must not throw its unsaved work away
            return
        self._stop.set()
        self._silence()
        self.exit()
