"""Pick sounds: first a bank, then one of the sounds in it. Stays open so that several can be tried.
For lip-sync it offers only the banks that make mouth tracks; for browsing, every bank."""
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import OptionList, Static
from textual.widgets.option_list import Option


class LipSyncPicker(ModalScreen):
    """Calls choose(bank name, file name) for each sound picked and stays open, above the log, which stays
    visible below it. Without choose, it closes with the choice (or None)."""

    CSS = """
    LipSyncPicker { background: transparent; }
    #picker { width: 100%; height: 1fr; margin: 1 0 13 0; border: round $accent; background: $surface; padding: 0 1; }
    #title { height: 1; text-style: bold; }
    #sounds { height: 1fr; }
    #message { height: 2; color: $text-muted; }
    """
    BINDINGS = [
        Binding("escape", "back", "Stop / back"),
        Binding("q", "close", "Close"),
    ]

    def __init__(self, audio, choose=None, lip_sync=True):
        super().__init__()
        self.audio, self.choose, self.lip_sync = audio, choose, lip_sync
        self.heading = "Lip-Sync" if lip_sync else "Sounds"
        self.bank = None            # None while choosing a bank
        self.names = []             # what each row of the list stands for

    def compose(self) -> ComposeResult:
        with Vertical(id="picker"):
            yield Static("", id="title")
            yield OptionList(id="sounds")
            yield Static("", id="message")

    def on_mount(self):
        self._fill()
        self.query_one(OptionList).focus()

    def _banks(self):
        """For lip-sync only the banks that make mouth tracks; the others have nothing to lip-sync."""
        return [name for name in self.audio.bank_names
                if not self.lip_sync or self.audio.bank(name).makes_mouth_tracks]

    def _fill(self, keep=0):
        sounds = self.query_one(OptionList)
        title, message = self.query_one("#title", Static), self.query_one("#message", Static)
        options = []
        if self.bank is None:
            self.names = self._banks()
            title.update(f"{self.heading}: choose a sound bank")
            for name in self.names:
                options.append(Option(f"{name}   ({len(self.audio.bank(name))} sounds)"))
            none = ("No sound bank makes mouth tracks. Turn it on for a bank with Edit Mouth Movements "
                    "(g), or set mouth_tracks: true for it in the config.") if self.lip_sync else \
                "There are no sound banks in the config."
            message.update("Enter opens the bank. Esc or q closes." if options else none)
        else:
            bank = self.audio.bank(self.bank)
            self.names = [file[0] for file in bank.files]
            title.update(f"{self.heading}: {self.bank}")
            for file in bank.files:
                if self.lip_sync:
                    has = "track" if bank.mouth_levels(file[2]) is not None else "no track (the mouth will flap)"
                else:
                    has = f"{file[2].get_length():.1f} s"
                options.append(Option(Text.assemble(f"{file[0]}  ", (has, "dim"))))
            plays = "plays the sound and moves the mouth" if self.lip_sync else "plays the sound"
            message.update(f"Enter {plays}; pick another when it ends. "
                           "Esc stops the sound, or goes back to the banks. q closes." if options
                           else "This bank has no sounds.")
        sounds.clear_options()
        sounds.add_options(options)
        if options:
            sounds.highlighted = min(keep, len(options) - 1)

    def on_option_list_option_selected(self, event):
        event.stop()        # the test screen has a handler for its own lists
        if self.bank is None:
            self.bank = self.names[event.option_index]
            self._fill()
        elif self.choose is not None:
            self.choose(self.bank, self.names[event.option_index])      # the log shows it; stay here
        else:
            self.dismiss((self.bank, self.names[event.option_index]))

    def action_back(self):
        if getattr(self.app, '_current', None) is not None:
            self.app._silence()             # a sound is playing: Esc ends it first
            return
        if self.bank is None:
            self.dismiss(None)
            return
        shown = self._banks().index(self.bank) if self.bank in self._banks() else 0
        self.bank = None
        self._fill(keep=shown)

    def action_close(self):
        self.dismiss(None)
