"""Screens for hand-tuning lip-sync: pick a sound, then play it and reshape how far the mouth opens."""
import os

import pygame
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Footer, OptionList, Static
from textual.widgets.option_list import Option

from audio import envelope
from audio.mouth_edit import STEP, TrackEditor, Transport
from config_file import ConfigFile, ConfigWriteError

TALL = 34               # terminal lines the full-size screen needs
EIGHTHS = " ▁▂▃▄▅▆▇█"


def layout_for(height):
    """(lines the jaw drops, graph lines, whether to draw the whole face) for a terminal this tall."""
    if height >= TALL:
        return 6, 8, True
    spare = max(6, height - 13)         # the jaw and the graph share what the rest of the screen leaves
    jaw = max(3, min(6, spare // 2))
    return jaw, max(3, min(8, spare - jaw)), False


def draw_mouth(level, jaw=6, face=True):
    """A mouth whose lower jaw drops with the level, `jaw` lines when fully open. The height does not change."""
    gap = round(level * jaw)
    if level > 0 and gap == 0:
        gap = 1
    if gap:
        mouth = ["╲▼▼▼▼▼▼▼▼▼▼▼╱"] + ["█" * 11] * gap + ["╱▲▲▲▲▲▲▲▲▲▲▲╲"]
    else:
        mouth = ["╲━━━━━━━━━━━╱"]
    if face:
        inside = ["  ◉       ◉  ", "      ▲      "] + mouth
        lines = ["╭─────────────────╮"] + [f"│{row:^17}│" for row in inside] + ["╰─────────────────╯"]
        height = jaw + 6
    else:
        lines = [f"{row:^17}" for row in mouth]
        height = jaw + 2
    return "\n".join(lines + [" " * len(lines[0])] * (height - len(lines)))


def window_start(cursor, count, width):
    """First step shown, keeping the cursor in the middle until the track's ends."""
    return max(0, min(cursor - width // 2, count - width))


def draw_graph(editor, loudness, width, rows=8):
    """The track as columns, one per step, with the sound's own loudness in a row below."""
    start = window_start(editor.cursor, len(editor), width)
    steps = range(start, min(len(editor), start + width))
    selected = editor.selection() if editor.anchor is not None else range(0)

    def style(i, colour):
        if i == editor.cursor:
            return f"{colour} on grey50"
        return f"{colour} on grey27" if i in selected else colour

    graph = Text()
    for row in range(rows - 1, -1, -1):
        for i in steps:
            eighths = round(editor.levels[i] * rows * 8) - row * 8
            graph.append(EIGHTHS[max(0, min(8, eighths))], style(i, "yellow" if editor.changed(i) else "green"))
        graph.append("\n")
    for i in steps:
        level = loudness[i] if i < len(loudness) else 0.0
        graph.append(EIGHTHS[round(level * 8)], style(i, "blue"))
    graph.append("\n")

    ruler = [" "] * len(steps)
    per_second = round(1 / STEP)
    for i in steps:
        if i % per_second == 0:
            label = f"|{i // per_second}s"
            column = i - start
            ruler[column:column + len(label)] = label[:len(ruler) - column]
    graph.append("".join(ruler), "dim")
    return graph


class MouthScreen(ModalScreen):
    CSS = """
    MouthScreen { align: center middle; }
    #box { width: 96%; height: auto; border: round $accent; background: $surface; padding: 0 1; }
    #title { height: 1; text-style: bold; }
    #face { height: auto; width: 100%; text-align: center; }
    #readout { height: 1; width: 100%; text-align: center; color: $accent; }
    #graph { height: auto; }
    #note { height: 1; color: $warning; }
    #keys { height: auto; color: $text-muted; }
    """
    BINDINGS = [
        Binding("space", "play", "Play"),
        Binding("r,home", "rewind", "Rewind"),
        Binding("left", "step(-1)", show=False),
        Binding("right", "step(1)", show=False),
        Binding("left_square_bracket,pageup", "step(-20)", show=False),
        Binding("right_square_bracket,pagedown", "step(20)", show=False),
        Binding("end", "step(1000000)", show=False),
        Binding("up", "nudge(0.1)", show=False),
        Binding("down", "nudge(-0.1)", show=False),
        Binding("v", "select", "Select"),
        Binding("u", "undo", "Undo"),
        Binding("g", "generate", "Redo"),
        Binding("s", "save", "Save"),
        Binding("escape,q", "close", "Close"),
    ]

    def __init__(self, bank, name, path, sound, angles=None):
        super().__init__()
        self.bank, self.name_, self.path, self.sound, self.angles = bank, name, path, sound, angles
        rate, _, channels = pygame.mixer.get_init()
        self.transport = Transport(sound.get_raw(), rate, channels, lambda raw: pygame.mixer.Sound(buffer=raw))
        self.loudness = envelope.from_sound(sound, pygame.mixer.get_init()) or []
        track = bank.mouth_levels(sound)
        if track is None:
            track = envelope.read_saved(path)
        self.editor = TrackEditor(self.loudness if track is None else track, self.transport.duration,
                                  saved=track is not None)
        self._new = track is None
        self._discard_armed = False

    def compose(self) -> ComposeResult:
        with Vertical(id="box"):
            yield Static("", id="title")
            yield Static("", id="face")
            yield Static("", id="readout")
            yield Static("", id="graph")
            yield Static("", id="note")
            yield Static("←/→ step  [ ] 1 s  ↑/↓ ±10%  0-9 set 0-90%  f full\n"
                         "Green: track  Yellow: not saved  Blue: loudness", id="keys")
            yield Footer()

    def on_mount(self):
        self.timer = self.set_interval(STEP / 2, self._follow, pause=True)
        self._say("No mouth track yet; this one is from the loudness. s saves it."
                  if self._new else "")
        self._draw()

    def on_resize(self):
        self.call_after_refresh(self._draw)

    def on_unmount(self):
        self.transport.pause()

    # ----- drawing -----

    def _say(self, text):
        self._discard_armed = False
        self.query_one("#note", Static).update(text)

    def _draw(self):
        editor = self.editor
        level = editor.levels[editor.cursor]
        state = "▶ playing" if self.transport.playing else "❚❚ paused"
        unsaved = "   *unsaved changes*" if editor.dirty else ""
        self.query_one("#title", Static).update(f"{self.bank.name}/{self.name_}{unsaved}")
        jaw, rows, face = layout_for(self.app.size.height)
        self.query_one("#face", Static).update(draw_mouth(level, jaw, face))
        readout = f"{state}   {self.transport.position():.2f} / {self.transport.duration:.2f} s   "
        readout += f"mouth {level:.0%} open"
        if self.angles:
            closed, opened = self.angles
            readout += f" ({closed + level * (opened - closed):.0f}°)"
        if editor.anchor is not None:
            readout += f"   {len(editor.selection())} steps selected"
        self.query_one("#readout", Static).update(readout)
        graph = self.query_one("#graph", Static)
        graph.update(draw_graph(editor, self.loudness, graph.content_size.width or 60, rows))

    def _follow(self):
        self.editor.move_to(self.transport.position() / STEP)
        if not self.transport.playing:
            self.timer.pause()
        self._draw()

    # ----- playing -----

    def _pause(self):
        """Stop where the screen shows, so an edit lands on the step being looked at."""
        if self.transport.playing:
            self.editor.move_to(self.transport.position() / STEP)
            self.transport.pause()
            self.timer.pause()

    def action_play(self):
        if self.transport.playing:
            self._pause()
        else:
            # carry on within the step if that is where playback stopped, else start at the cursor
            position = self.transport.position()
            if int(position / STEP) != self.editor.cursor:
                self.transport.seek(self.editor.cursor * STEP)
            self.editor.anchor = None
            self.transport.play()
            self.timer.resume()
        self._say("")
        self._draw()

    def _go(self, index):
        self.editor.move_to(index)
        self.transport.seek(self.editor.cursor * STEP)
        self._draw()

    def action_rewind(self):
        self.editor.anchor = None
        self._go(0)

    def action_step(self, steps: int):
        if self.transport.playing:
            self.editor.move_to(self.transport.position() / STEP)
        self._go(self.editor.cursor + steps)

    # ----- editing -----

    def on_key(self, event):
        key = event.character
        if key and key in "0123456789f":
            event.stop()
            self._pause()
            self.editor.set_level(1.0 if key == "f" else int(key) / 10)
            self._say("")
            self._draw()

    def action_nudge(self, amount: float):
        self._pause()
        self.editor.nudge(amount)
        self._say("")
        self._draw()

    def action_select(self):
        self._pause()
        self.editor.toggle_selection()
        self._say("Move to the other end, set a level. v ends selecting."
                  if self.editor.anchor is not None else "")
        self._draw()

    def action_undo(self):
        self._pause()
        self._say("" if self.editor.undo() else "Nothing to undo.")
        self._draw()

    def action_generate(self):
        self._pause()
        if not self.loudness:
            self._say("Cannot work one out: the mixer is not 16-bit.")
            return
        self.editor.replace(self.loudness)
        self._say("Redone from the loudness. u undoes it.")
        self._draw()

    # ----- save, close -----

    def action_save(self):
        track = self.editor.track()
        try:
            envelope.write(self.path, track)
        except OSError as error:
            self._say(f"Could not save: {error}")
            return
        self.bank.set_mouth_levels(self.sound, track)
        self.editor.mark_saved()
        self._say("Saved. Restart the background service (stop, start) to use it.")
        self._draw()

    def action_close(self):
        self._pause()
        # a track that was only offered, and not touched, is nothing to lose
        touched = self.editor.dirty and not (self._new and self.editor.track() == self.loudness)
        if touched and not self._discard_armed:
            self._say("Unsaved changes. Press s to save, or Esc again to discard them.")
            self._discard_armed = True
            self._draw()
            return
        self.dismiss()


class SoundPicker(ModalScreen):
    """Every bank and its sounds, and which banks make mouth tracks."""

    CSS = """
    SoundPicker { align: center middle; }
    #box { width: 80; height: 90%; border: round $accent; background: $surface; padding: 0 1; }
    #title { height: 1; text-style: bold; }
    #sounds { height: 1fr; }
    #message { height: 3; color: $warning; }
    """
    BINDINGS = [
        Binding("enter", "open", "Edit sound"),
        Binding("g", "toggle", "Generate on/off for bank"),
        Binding("escape,q", "close", "Close"),
    ]

    def __init__(self, audio, angles=None, config_path=None):
        super().__init__()
        self.audio, self.angles, self.config_path = audio, angles, config_path
        self.rows = []          # (bank name, (file name, path, sound) or None for the bank's own line)
        self._busy = False

    def compose(self) -> ComposeResult:
        with Vertical(id="box"):
            yield Static("Mouth movements", id="title")
            yield OptionList(id="sounds")
            yield Static("Enter on a sound edits its mouth track. g turns making tracks on or off for "
                         "the highlighted bank.", id="message")
            yield Footer()

    def on_mount(self):
        self._fill()
        self.query_one(OptionList).focus()

    def on_screen_resume(self):
        self._fill()

    def _fill(self):
        sounds = self.query_one(OptionList)
        selected = sounds.highlighted or 0
        self.rows, options = [], []
        for name in self.audio.bank_names:
            bank = self.audio.bank(name)
            self.rows.append((name, None))
            making = "on" if bank.makes_mouth_tracks else "off"
            options.append(Option(Text(f"{name}   (making tracks: {making})", style="bold")))
            for file in bank.files:
                self.rows.append((name, file))
                has = "track" if bank.mouth_levels(file[2]) is not None else "no track"
                options.append(Option(Text.assemble(f"    {file[0]}  ", (has, "dim"))))
        sounds.clear_options()
        sounds.add_options(options)
        if options:
            sounds.highlighted = min(selected, len(options) - 1)

    def _say(self, text):
        self.query_one("#message", Static).update(text)

    def _row(self):
        highlighted = self.query_one(OptionList).highlighted
        return self.rows[highlighted] if highlighted is not None else (None, None)

    def on_option_list_option_selected(self, event):
        event.stop()        # the test screen has a handler for its own lists
        self.action_open()

    def action_open(self):
        name, file = self._row()
        if self._busy or file is None:
            return
        try:
            screen = MouthScreen(self.audio.bank(name), *file, angles=self.angles)
        except Exception as error:      # an odd sound must not take the menu down
            self._say(f"Could not open {file[0]}: {type(error).__name__}: {error}")
            return
        self.app.push_screen(screen)

    def action_toggle(self):
        name, _ = self._row()
        if self._busy or name is None:
            return
        on = not self.audio.bank(name).makes_mouth_tracks
        try:
            file = ConfigFile(self.config_path)
            banks = file.values("audio_player").get("sound_banks") or {}
            banks[name] = {**(banks.get(name) or {}), "mouth_tracks": on}
            file.set("audio_player", "sound_banks", banks)
            file.save()
        except ConfigWriteError as error:
            self._say(str(error))
            return
        except Exception as error:      # e.g. a config file that is not valid YAML
            self._say(f"Could not save: {type(error).__name__}: {error}")
            return
        self._busy = True
        self._say(f"Saved. Making the tracks for {name}..." if on else
                  f"Saved: no new tracks are made for {name}. Tracks already saved are still used.")
        self.run_worker(lambda: self._apply(name, on), thread=True)

    def _apply(self, name, on):
        try:
            self.audio.bank(name).set_makes_mouth_tracks(on)
        finally:
            self.app.call_from_thread(self._applied, name, on)

    def _applied(self, name, on):
        self._busy = False
        if on:
            self._say(f"Tracks for {name} are ready.")
        self._fill()

    def action_close(self):
        if not self._busy:
            self.dismiss()
