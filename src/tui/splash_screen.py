"""The opening screen: the logo, the version, and what the program printed while it loaded its components."""
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import RichLog, Static

from terminal_helper import LOGO


class SplashScreen(ModalScreen):
    CSS = """
    SplashScreen { align: center middle; }
    #splash { width: 80; height: 90%; border: round $accent; background: $surface; padding: 0 1; }
    #logo { height: auto; color: $accent; text-style: bold; }
    #tagline { height: 1; content-align: center middle; text-style: bold; margin-bottom: 1; }
    #loading { height: 1fr; }
    #continue { height: 1; content-align: center middle; color: $text-muted; }
    """
    BINDINGS = [Binding("escape", "close", show=False)]

    def __init__(self, version, lines):
        super().__init__()
        self.version, self.lines = version, lines

    def compose(self) -> ComposeResult:
        with Vertical(id="splash"):
            yield Static(LOGO.strip("\n"), id="logo")
            yield Static(f"Penny Arcade Framework - {self.version}".rstrip(" -"), id="tagline")
            yield RichLog(id="loading", wrap=True, markup=False)
            yield Static("Press any key to continue", id="continue")

    def on_mount(self):
        log = self.query_one("#loading", RichLog)
        log.border_title = "Loading"
        for line in self.lines:
            log.write(line)
        log.scroll_end(animate=False)

    def on_key(self, event):
        event.stop()
        self.dismiss()

    def action_close(self):
        self.dismiss()
