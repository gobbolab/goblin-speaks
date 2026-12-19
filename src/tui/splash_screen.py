"""The opening screen: the logo, the version, and what the program printed while it loaded its components."""
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Center, Vertical
from textual.screen import ModalScreen
from textual.widgets import RichLog, Static

from terminal_helper import LOGO


def summary_lines(player):
    """A short account of what was loaded, from the player itself; the full loading output is in the log."""
    components = dict(player.components)
    audio = components.pop('audio', None)
    lines = [f"Components ({len(components)})"]
    lines += [f"    {name}   {type(component).__name__}" for name, component in components.items()]
    if audio is not None:
        banks = list(getattr(audio, 'bank_names', []))
        total = sum(len(audio.bank(name)) for name in banks)
        lines += ["", f"Sounds: {total} files in {len(banks)} banks"]
        for name in banks:
            bank = audio.bank(name)
            tracks = "mouth tracks on" if bank.makes_mouth_tracks else "mouth tracks off"
            lines.append(f"    {name}   {len(bank)} files, {tracks}")
    activators = [type(activator).__name__ for activator in getattr(player, 'activators', [])]
    lines += ["", f"Activators: {', '.join(activators) if activators else 'none'}"]
    sequences = player.sequence_names
    lines.append(f"Sequences: {', '.join(sequences) if sequences else 'none'}")
    return lines


class SplashScreen(ModalScreen):
    CSS = """
    SplashScreen { background: $surface; }
    #splash { width: 100%; height: 100%; border: round $accent; padding: 0 1; }
    #logobox { height: auto; }
    #logo { height: auto; width: auto; color: $accent; text-style: bold; }
    #tagline { height: 1; width: 100%; content-align: center middle; text-style: bold; margin-bottom: 1; }
    #loading { height: 1fr; width: 100%; }
    #continue { height: 1; width: 100%; content-align: center middle; color: $text-muted; }
    """
    BINDINGS = [Binding("escape", "close", show=False)]

    def __init__(self, version, lines):
        super().__init__()
        self.version, self.lines = version, lines

    def compose(self) -> ComposeResult:
        with Vertical(id="splash"):
            with Center(id="logobox"):
                yield Static(LOGO.strip("\n"), id="logo")
            yield Static(f"Penny Arcade Framework - {self.version}".rstrip(" -"), id="tagline")
            yield RichLog(id="loading", wrap=True, markup=False)
            yield Static("Up/Down scroll   Any other key continues", id="continue")

    def on_mount(self):
        log = self.query_one("#loading", RichLog)
        log.border_title = "Loaded"
        for line in self.lines:
            log.write(line)
        log.scroll_end(animate=False)

    SCROLL_KEYS = {"up": "scroll_up", "down": "scroll_down", "pageup": "scroll_page_up",
                   "pagedown": "scroll_page_down", "home": "scroll_home", "end": "scroll_end"}

    def on_key(self, event):
        event.stop()
        scroll = self.SCROLL_KEYS.get(event.key)
        if scroll:                       # scrolling the loading output must not close the screen
            getattr(self.query_one("#loading", RichLog), scroll)(animate=False)
        else:
            self.dismiss()

    def action_close(self):
        self.dismiss()
