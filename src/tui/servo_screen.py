"""Screen for finding a servo's end angles: a big readout, a gauge and the keys that move it."""
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Digits, Input, Static

GAUGE_WIDTH = 61        # characters; 0 to 180 degrees is about 3 degrees a character


class ServoJog:
    """The servo and the angles marked so far. No display, so it can be tested alone."""

    def __init__(self, servo, base_angle, marks):
        self.servo = servo
        self.top = getattr(servo, 'actuation_range', None) or 180
        self.marks = list(marks)                    # (letter, name, config key, config value)
        self.marked = {}                            # config key -> angle
        self.sent = servo.angle is not None         # False until the servo has been told an angle
        self.angle = int(round(servo.angle if self.sent else base_angle))

    def go_to(self, angle):
        angle = max(0, min(self.top, int(angle)))
        self.servo.angle = angle            # first, so that a servo that cannot be reached leaves the screen as it was
        self.angle, self.sent = angle, True

    def move_by(self, degrees):
        self.go_to(self.angle + degrees)

    def mark(self, letter):
        """Mark the current angle. Returns the mark's name, or None if the key is not a mark or the servo is unsent."""
        for key, name, config_key, _ in self.marks:
            if key == letter:
                if not self.sent:
                    return None
                self.marked[config_key] = self.angle
                return name
        return None

    def swap(self):
        """Go to the other marked angle. False until both are marked."""
        if len(self.marked) < len(self.marks):
            return False
        others = [a for a in self.marked.values() if a != self.angle] or list(self.marked.values())
        self.go_to(others[0])
        return True


class ServoScreen(ModalScreen):
    CSS = """
    ServoScreen { align: center middle; }
    #box { width: 80; height: auto; border: round $accent; background: $surface; padding: 1 2; }
    #title { text-style: bold; width: 100%; content-align: center middle; }
    #channel { width: 100%; content-align: center middle; color: $accent; }
    #angle { width: 100%; text-align: center; margin: 1 0 0 0; }
    #unit { width: 100%; content-align: center middle; color: $text-muted; }
    #gauge { height: 3; margin: 1 0; }
    #marks { height: auto; margin-bottom: 1; }
    #note { height: 1; color: $warning; margin-bottom: 1; }
    #keys { height: auto; border: round $primary; padding: 0 1; }
    #entry { display: none; margin-top: 1; }
    """
    AUTO_FOCUS = ""         # the angle entry stays out of the way until g is pressed
    BINDINGS = [
        Binding("right", "move(1)", "+1", show=False),
        Binding("left", "move(-1)", "-1", show=False),
        Binding("up", "move(10)", "+10", show=False),
        Binding("down", "move(-10)", "-10", show=False),
        Binding("g", "go", "Go to angle", show=False),
        Binding("t", "swap", "Swap", show=False),
        Binding("enter", "save", "Save", show=False),
        Binding("escape", "close", "Done", show=False),
    ]

    def __init__(self, title, jog, channel=None, channel_key=None):
        super().__init__()
        self.title_, self.jog = title, jog
        self.channel, self.channel_key = channel, channel_key
        self._discard_armed = False

    def compose(self) -> ComposeResult:
        with Vertical(id="box"):
            yield Static(self.title_, id="title")
            if self.channel is not None:
                yield Static(f"The config expects this servo on channel {self.channel} ({self.channel_key})", id="channel")
            yield Digits("", id="angle")
            yield Static("degrees", id="unit")
            yield Static("", id="gauge")
            yield Static("", id="marks")
            yield Static("", id="note")
            yield Static(self._keys_text(), id="keys")
            yield Input(placeholder="angle, then Enter (Esc cancels)", id="entry", type="integer")

    def on_mount(self):
        self.query_one("#keys").border_title = "Controls"
        self._draw()

    # ----- drawing -----

    @staticmethod
    def _key(keys, meaning, colour="cyan"):
        """One control: the key in bold on a colour, then what it does."""
        text = Text()
        text.append(f" {keys} ", style=f"bold black on {colour}")
        text.append(f" {meaning}")
        return text

    def _keys_text(self):
        """The controls, a line per kind, each key standing out from what it does."""
        sep = Text("   ")
        moves = Text.assemble(self._key("←  →", "1 degree"), sep, self._key("↑  ↓", "10 degrees"), sep,
                              self._key("g", "type an angle"))
        marks = Text()
        for letter, name, _, _ in self.jog.marks:
            marks.append_text(self._key(letter, f"mark as {name}", "green"))
            marks.append("   ")
        marks.append_text(self._key("t", "swap between the marks", "yellow"))
        done = Text.assemble(self._key("Enter", "save the marks to the config", "magenta"), sep,
                             self._key("Esc", "close without saving", "red"))
        return Text("\n").join([moves, marks, done])

    def _draw(self, note="", warn=False):
        self._discard_armed = warn
        jog = self.jog
        self.query_one("#angle", Digits).update(str(jog.angle))
        self.query_one("#gauge", Static).update(self._gauge())
        self.query_one("#marks", Static).update(self._marks_text())
        if not jog.sent and not note:
            note = "The servo has not been told an angle yet. The first move sends it."
        self.query_one("#note", Static).update(note)

    def _position(self, angle):
        return round(angle / self.jog.top * (GAUGE_WIDTH - 1))

    def _gauge(self):
        jog = self.jog
        cells = [Text("─", style="dim") for _ in range(GAUGE_WIDTH)]
        for letter, name, key, _ in jog.marks:
            if key in jog.marked:
                cells[self._position(jog.marked[key])] = Text(letter.upper(), style="bold green")
        cells[self._position(jog.angle)] = Text("●", style="bold yellow" if jog.sent else "dim yellow")
        line = Text.assemble(*cells)
        scale = f"0°{'':{GAUGE_WIDTH // 2 - 4}}{jog.top // 2}°{'':{GAUGE_WIDTH - GAUGE_WIDTH // 2 - 6}}{jog.top}°"
        return Text.assemble(Text("┠", style="dim"), line, Text("┨\n", style="dim"),
                             Text(" " + scale, style="dim"))

    def _marks_text(self):
        jog = self.jog
        lines = Text()
        for letter, name, key, current in jog.marks:
            marked = jog.marked.get(key)
            lines.append(f" {letter.upper()}  {name:<8}", style="bold")
            lines.append(f"{marked}°" if marked is not None else "not marked", style="green" if marked is not None else "dim")
            lines.append(f"      {key}: config has {current}°\n", style="dim")
        return lines

    # ----- keys -----

    def on_key(self, event):
        if self.query_one("#entry", Input).has_focus:
            return
        name = self.jog.mark(event.character or "") if event.character else None
        if name is not None:
            event.stop()
            self._draw(f"Marked {name} at {self.jog.angle}°.")
        elif event.character and any(event.character == m[0] for m in self.jog.marks):
            event.stop()
            self._draw("Move the servo first, then mark.")

    def action_move(self, degrees: int):
        if self.query_one("#entry", Input).has_focus:
            return
        if not self._moved(self.jog.move_by, degrees):
            return
        self._draw("At the end of the servo's range." if self.jog.angle in (0, self.jog.top) else "")

    def action_swap(self):
        if self.query_one("#entry", Input).has_focus:
            return
        try:
            swapped = self.jog.swap()
        except Exception as error:
            self._draw(self._unreachable(error))
            return
        self._draw() if swapped else self._draw("Mark both angles first, then t swaps between them.")

    def action_go(self):
        entry = self.query_one("#entry", Input)
        if entry.has_focus:
            return
        entry.value = ""
        entry.styles.display = "block"
        entry.focus()

    def on_input_submitted(self, event: Input.Submitted):
        event.stop()
        self._hide_entry()
        if event.value.strip() and not self._moved(self.jog.go_to, int(event.value)):
            return
        self._draw()

    @staticmethod
    def _unreachable(error):
        return f"Could not reach the servo: {type(error).__name__}: {error}. Check the I2C wiring and the servo supply."

    def _moved(self, move, amount):
        """Move the servo. A servo that cannot be reached (a loose wire, a board without power) is a message on
        the screen, not a crash of the whole menu."""
        try:
            move(amount)
        except Exception as error:
            self._draw(self._unreachable(error))
            return False
        return True

    def _hide_entry(self):
        entry = self.query_one("#entry", Input)
        entry.styles.display = "none"
        self.set_focus(None)

    def action_close(self):
        if self.query_one("#entry", Input).has_focus:
            self._hide_entry()
            return
        if self.jog.marked and not self._discard_armed:
            self._draw("The marked angles are not saved. Enter saves them; Esc again throws them away.", warn=True)
            return
        self.dismiss({"marked": dict(self.jog.marked), "save": False})

    def action_save(self):
        if self.query_one("#entry", Input).has_focus:
            return
        if not self.jog.marked:
            self._draw("Nothing marked yet. Mark an angle first.")
            return
        self.dismiss({"marked": dict(self.jog.marked), "save": True})
