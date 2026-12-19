"""The opening screen: the logo, the version, and what the program printed while it loaded its components."""
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Center, Vertical
from textual.screen import ModalScreen
from textual.widgets import RichLog, Static

from terminal_helper import LOGO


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
        log.border_title = "Loading"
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
