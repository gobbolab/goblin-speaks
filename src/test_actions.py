"""What a component offers the test screen. Plain Python, so components need no TUI library."""
import inspect
from dataclasses import dataclass
from typing import Callable


@dataclass
class Action:
    """One entry in the test screen's action list.

    func runs in a background thread and may print; the output appears in the log pane.
    stoppable: func(stop) runs until stop.is_set(); pressing Enter again or Esc sets it.
    interactive: func reads the keyboard itself (input()); the screen is suspended while it runs.
    """
    label: str
    func: Callable
    stoppable: bool = False
    interactive: bool = False


class AdjustAction(Action):
    """Opens the test screen's servo jogging screen instead of running a function.

    servo        the servo to move (needs an `angle` it can be set to, optionally `actuation_range`)
    title        shown at the top of the screen
    base_angle   where to start from while the servo has never been given an angle
    marks        [(key letter, name, config key, the config's current value)], the angles to find
    channel      the servo channel the config expects it on, and channel_key the config key holding it
    """

    def __init__(self, label, servo, title, base_angle, marks, channel=None, channel_key=None):
        super().__init__(label, lambda: None)
        self.servo, self.title, self.base_angle, self.marks = servo, title, base_angle, marks
        self.channel, self.channel_key = channel, channel_key


class MouthEditorAction(Action):
    """Opens the test screen's mouth track editor for the sounds of an audio player."""

    def __init__(self, audio):
        super().__init__("Edit Mouth Movements", lambda: None)
        self.audio = audio


class LipSyncAction(Action):
    """Opens the test screen's sound picker (banks, then the sounds in one), then runs play(bank, file name).

    Only banks that make mouth tracks are offered."""

    def __init__(self, label, audio, play):
        super().__init__(label, lambda: None)
        self.audio, self.play = audio, play


class BrowseSoundsAction(LipSyncAction):
    """The sound picker over every bank, then play(bank, file name) for each sound chosen. No mouth involved."""


class SequenceAction(Action):
    """Plays a configured sequence; it may be chosen while another one plays, and says it was ignored."""


class ConfigAction(Action):
    """Opens the settings editor instead of running a function."""

    def __init__(self, name, prefix, fields, limits=None):
        super().__init__("Edit Config", lambda: None)
        self.name, self.prefix, self.fields, self.limits = name, prefix, fields, limits or {}


SEQUENCES = "Sequences"
SOUNDS = "sounds"            # the audio player's entry: it is part of the machine, not one of its components
SOUNDS_PREFIX = "audio_player"


def build_entries(player, source=None):
    """What the menu and the web page list: [(label, component or None, [Action])], the sequences first.
    `source`, when given, names who plays a sequence in the play log (the player's own default is "menu")."""
    entries = []
    if player.sequence_names:
        plays = [SequenceAction(f"Play {name}", (lambda n=name: player.play(n, source)) if source else (lambda n=name: player.play(n)))
                 for name in player.sequence_names]
        entries.append((SEQUENCES, player, plays))      # the player's status() is the play count
    audio = getattr(player, 'audio', None)
    for name, component in player.components.items():
        actions = actions_for(component, player.components, audio)
        fields = getattr(component, 'config_fields', lambda: [])()
        limits = getattr(component, 'config_limits', lambda: {})()
        actions.append(ConfigAction(name, f"components.{name}", fields, limits))
        entries.append((name, component, actions))
    if audio is not None:
        actions = actions_for(audio)
        fields = getattr(audio, 'config_fields', lambda: [])()
        actions.append(ConfigAction(SOUNDS, SOUNDS_PREFIX, fields, getattr(audio, 'config_limits', lambda: {})()))
        entries.append((SOUNDS, audio, actions))
    return entries


def config_prefix(name):
    """Where an entry's settings are in the config."""
    return SOUNDS_PREFIX if name == SOUNDS else f"components.{name}"


def actions_for(component, components=None, audio=None):
    """The component's own test_actions(), or its plain test() as one interactive entry.

    A component whose test_actions takes a `components` argument is given all the machine's components
    (name -> component), and one that takes `audio` is given the audio player, for tests that involve
    another part of the machine, such as lip-sync."""
    own = getattr(component, 'test_actions', None)
    if own is not None:
        wanted = inspect.signature(own).parameters
        given = {}
        if components is not None and 'components' in wanted:
            given['components'] = components
        if audio is not None and 'audio' in wanted:
            given['audio'] = audio
        return list(own(**given))
    if callable(getattr(component, 'test', None)):
        return [Action("Run test", component.test, interactive=True)]
    return []


def status_of(component):
    """One short line of live state, or '' when the component has none."""
    status = getattr(component, 'status', None)
    if status is None:
        return ''
    try:
        return str(status())
    except Exception as error:
        return f"status unavailable: {error}"
