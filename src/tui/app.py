"""Full-screen test console: components on the left, their actions on the right, a live log below."""
import threading

from textual import events
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Footer, Header, OptionList, RichLog, Static
from textual.widgets.option_list import Option

from test_actions import Action, actions_for, status_of

SEQUENCES = "Sequences"


class TestApp(App):
    TITLE = "Goblin Speaks"
    CSS = """
    #main { height: 1fr; }
    #components { width: 30; border: round $primary; }
    #right { width: 1fr; }
    #actions { height: 1fr; border: round $primary; }
    #status { height: 3; border: round $secondary; padding: 0 1; }
    #log { height: 12; border: round $secondary; }
    OptionList:focus { border: round $accent; }
    """
    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("escape", "stop", "Stop"),
        Binding("left", "pane('components')", "Components"),
        Binding("right", "pane('actions')", "Actions"),
        Binding("tab", "toggle_pane", "Switch pane", show=False),
    ]

    def __init__(self, player, version=""):
        super().__init__()
        self.player = player
        self.sub_title = version
        self._entries = self._build_entries()    # [(label, component or None, [Action])]
        self._current = None                      # running Action
        self._stop = threading.Event()

    def _build_entries(self):
        entries = []
        if self.player.sequence_names:
            plays = [Action(f"Play {name}", lambda n=name: self.player.play(n))
                     for name in self.player.sequence_names]
            entries.append((SEQUENCES, None, plays))
        for name, component in self.player.components.items():
            actions = actions_for(component)
            if actions:
                entries.append((name, component, actions))
        return entries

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
        self.query_one("#components", OptionList).border_title = "Components"
        self.query_one("#actions", OptionList).border_title = "Actions"
        self.query_one("#status", Static).border_title = "Status"
        self.query_one("#log", RichLog).border_title = "Log"
        self.begin_capture_print(self, stdout=True, stderr=True)    # components print; show it in the log
        components = self.query_one("#components", OptionList)
        components.focus()
        if self._entries:
            components.highlighted = 0
        self.set_interval(0.5, self._refresh_status)

    def on_print(self, event: events.Print):
        text = event.text.rstrip("\n")
        if text.strip():
            self._write(text)

    def _write(self, text):
        self.query_one("#log", RichLog).write(text)

    # ----- selection -----

    @property
    def _entry(self):
        highlighted = self.query_one("#components", OptionList).highlighted
        return self._entries[highlighted] if highlighted is not None else None

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted):
        if event.option_list.id == "components":
            self._show_actions()

    def _show_actions(self):
        actions = self.query_one("#actions", OptionList)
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
        actions = self.query_one("#actions", OptionList)
        entry = self._entry
        if not entry:
            return
        selected = actions.highlighted
        for index, action in enumerate(entry[2]):
            actions.replace_option_prompt_at_index(index, self._label(action))
        actions.highlighted = selected

    def _refresh_status(self):
        entry = self._entry
        text = status_of(entry[1]) if entry and entry[1] is not None else ""
        self.query_one("#status", Static).update(text or "-")

    # ----- running -----

    def on_option_list_option_selected(self, event: OptionList.OptionSelected):
        if event.option_list.id == "components":
            self.query_one("#actions", OptionList).focus()
            return
        entry = self._entry
        if entry:
            self._activate(entry[2][event.option_index])

    def _activate(self, action):
        if self._current is not None:
            if action is self._current and action.stoppable:
                self.action_stop()
            else:
                self._write(f"Busy with '{self._current.label}'. Press Esc to stop it first.")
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

    # ----- keys -----

    def action_stop(self):
        if self._current is None:
            return
        if self._current.stoppable:
            self._write("Stopping...")
            self._stop.set()
        else:
            self._write(f"'{self._current.label}' cannot be interrupted; it will finish on its own.")

    def action_pane(self, name):
        self.query_one(f"#{name}", OptionList).focus()

    def action_toggle_pane(self):
        target = "actions" if self.query_one("#components").has_focus else "components"
        self.action_pane(target)

    async def action_quit(self):
        self._stop.set()
        self.exit()
