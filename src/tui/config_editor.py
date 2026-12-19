"""Modal editor for one component's settings."""
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import DataTable, Footer, Input, Static

from settings import bad_limit
from config_file import ConfigFile, ConfigWriteError, check_type, parse_value, show_value

HIDDEN = {'type', 'class'}      # these choose the component, so they are not edited here


class ConfigEditor(ModalScreen):
    CSS = """
    ConfigEditor { align: center middle; }
    #box { width: 96%; height: 92%; border: round $accent; background: $surface; padding: 0 1; }
    #title { height: 1; text-style: bold; }
    #table { height: 1fr; }
    #message { height: 2; }
    #entry { display: none; }
    """
    BINDINGS = [
        Binding("enter", "edit", "Edit"),
        Binding("a", "add", "Add setting"),
        Binding("d", "reset", "Reset to default"),
        Binding("s", "save", "Save"),
        Binding("escape", "close", "Close"),
    ]

    def __init__(self, name, prefix, fields, path=None, limits=None):
        super().__init__()
        self.limits = limits or {}
        self.name_, self.prefix = name, prefix
        self.fields = {key: (default, text) for key, default, text in fields}
        self.order = [key for key, _, _ in fields]
        self.file = ConfigFile(path)
        self.mode = None            # None, 'edit', 'add_key', 'add_value'
        self.target = None
        self._discard_armed = False

    def compose(self) -> ComposeResult:
        with Vertical(id="box"):
            yield Static("", id="title")
            yield DataTable(id="table", cursor_type="row", zebra_stripes=True)
            yield Static("", id="message")
            yield Input(id="entry")
            yield Footer()

    def on_mount(self):
        table = self.query_one(DataTable)
        table.add_column("Setting", key="setting")
        table.add_column("Value", key="value")
        table.add_column("Default", key="default")
        table.add_column("What it does", key="what")
        self._fill()
        table.focus()
        self._say("Enter edits the highlighted setting. Saving reloads the components here. "
                  "Saving rewrites the file without its comments and keeps a .bak copy.")

    # ----- table -----

    def _keys(self):
        current = self.file.values(self.prefix)
        extra = [key for key in current if key not in self.fields and key not in HIDDEN]
        return self.order + extra, current

    def _fill(self, keep=None):
        table = self.query_one(DataTable)
        keys, current = self._keys()
        table.clear()
        for key in keys:
            default, text = self.fields.get(key, (None, "(not a known setting for this component)"))
            if key in current:
                value = Text(show_value(current[key]), style="bold green")
            else:
                value = Text((show_value(default) if default is not None else "-") + "  (default)", style="dim")
            table.add_row(key, value, show_value(default) if key in self.fields else "", text, key=key)
        if keep in keys:
            table.move_cursor(row=keys.index(keep))
        mark = "  *unsaved changes*" if self.file.dirty else ""
        self.query_one("#title").update(f"Settings for {self.name_} ({self.prefix}){mark}")

    def _say(self, text, error=False):
        message = self.query_one("#message")
        message.update(Text(text, style="bold red" if error else ""))

    def _current_key(self):
        table = self.query_one(DataTable)
        keys, _ = self._keys()
        row = table.cursor_row
        return keys[row] if 0 <= row < len(keys) else None

    # ----- input -----

    def _ask(self, mode, prompt, value=""):
        self.mode = mode
        entry = self.query_one(Input)
        entry.display = True
        entry.placeholder = prompt
        entry.value = value
        entry.focus()
        self._say(prompt)

    def _done_asking(self):
        self.mode = None
        entry = self.query_one(Input)
        entry.display = False
        self.query_one(DataTable).focus()

    def action_edit(self):
        if self.mode is not None:
            return
        key = self._current_key()
        if key is None:
            return
        _, current = self._keys()
        default = self.fields.get(key, (None, ""))[0]
        value = current.get(key, default)
        self.target = key
        self._ask('edit', f"New value for {key} (numbers, true/false, [1, 2] and text work; Esc cancels)",
                  show_value(value) if value is not None else "")

    def action_add(self):
        if self.mode is None:
            self._ask('add_key', "Name of the setting to add (Esc cancels)")

    def action_reset(self):
        if self.mode is not None:
            return
        key = self._current_key()
        if key is None:
            return
        self.file.unset(self.prefix, key)
        self._fill(key)
        self._say(f"{key} reset to its default. Press s to save.")

    def on_data_table_row_selected(self, event: DataTable.RowSelected):
        self.action_edit()

    def on_input_submitted(self, event: Input.Submitted):
        text = event.value.strip()
        if self.mode == 'add_key':
            if not text or text in HIDDEN:
                self._say("Enter a setting name.", error=True)
                return
            self.target = text
            self._ask('add_value', f"Value for {text}")
            return
        if self.mode in ('edit', 'add_value'):
            try:
                value = parse_value(text)
            except Exception as error:
                self._say(f"Could not read that value: {error}", error=True)
                return
            problem = check_type(self.fields.get(self.target, (None, ""))[0], value)
            if problem is None and self.target in self.limits:
                problem = bad_limit(value, self.limits[self.target])
            if problem:
                self._say(f"{self.target}: {problem}", error=True)
                return
            self.file.set(self.prefix, self.target, value)
            key = self.target
            self._done_asking()
            self._fill(key)
            self._say(f"{key} set to {show_value(value)}. Press s to save.")

    # ----- save, close -----

    def action_save(self):
        if self.mode is not None:
            return
        try:
            backup = self.file.save()
        except ConfigWriteError as error:
            self._say(str(error), error=True)
            return
        self._discard_armed = False
        self._fill(self._current_key())
        note = f" Previous file kept as {backup}." if backup else " No backup could be made."
        self._say(f"Saved.{note} Components reload now; the background service needs "
                  "goblin-speaks stop then start to pick the change up.")
        notify = getattr(self.app, 'config_saved', None)
        if notify:
            notify(backup)

    def action_close(self):
        if self.mode is not None:
            self._done_asking()
            self._say("Cancelled.")
            return
        if self.file.dirty and not self._discard_armed:
            self._discard_armed = True
            self._say("Unsaved changes. Press s to save, or Esc again to discard them.", error=True)
            return
        self.dismiss(not self.file.dirty)
