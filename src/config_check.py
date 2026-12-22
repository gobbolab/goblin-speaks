"""Checks a config file without touching any hardware.

Used when the machine starts, by `goblin-speaks check`, and after a save in the menu. It reads the file and
looks at the component classes (never builds them), so it can run anywhere the code can be imported."""
import difflib
import inspect
import os
import re
import sys
from dataclasses import dataclass

import yaml

from config import CONFIG_VERSION
from config_file import check_type
from settings import bad_limit

ERROR, WARNING = "error", "warning"

TOP_LEVEL = ("config_version", "components", "activators", "sequences", "audio_player", "update", "plugins", "web",
             "backup")
AUDIO_PLAYER_KEYS = ("sounds_dir", "sound_banks", "mouth_tracks")
RESERVED_NAMES = ("audio", "sounds")        # the sound player is part of the machine; these would only confuse
BANK_KEYS = ("mode", "mouth_tracks")
SOUND_SUFFIXES = ('.mp3', '.wav', '.flac')
KINDS = ("animatronic", "dispenser", "activator")


@dataclass
class Finding:
    level: str
    path: str
    message: str
    hint: str = ""

    def __str__(self):
        where = f"{self.path}: " if self.path else ""
        hint = f"  ({self.hint})" if self.hint else ""
        return f"{self.level.capitalize()}: {where}{self.message}{hint}"


def errors_in(findings):
    return [f for f in findings if f.level == ERROR]


def warnings_in(findings):
    return [f for f in findings if f.level == WARNING]


def _suggest(name, known):
    close = difflib.get_close_matches(str(name), [str(k) for k in known], n=1)
    return f"did you mean '{close[0]}'?" if close else ""


# ----- what the component classes say about themselves -----

class _Spec:
    """A class's CONFIG_FIELDS, LIMITS and the keys that hold pins or servo channels, read from its module.
    A plugin that defines the same module-level names is checked the same way; one that does not is not."""

    def __init__(self, cls):
        module = sys.modules.get(cls.__module__)
        self.fields = getattr(module, 'CONFIG_FIELDS', None)
        self.limits = getattr(module, 'LIMITS', {}) or {}
        self.gpio_keys = getattr(module, 'GPIO_PIN_KEYS', ())
        self.channel_keys = getattr(module, 'CHANNEL_KEYS', ())

    @property
    def defaults(self):
        return {key: default for key, default, _ in self.fields or []}


def _registry():
    """{kind: (built-in classes by name, plugin classes by name)}. ImportError if a hardware library is missing."""
    from activator import ActivatorFactory
    from activator.base import Activator
    from animatronic import AnimatronicFactory
    from animatronic.base import Animatronic
    from dispenser import DispenserFactory
    from dispenser.base import Dispenser
    from plugin import PluginLoader
    kinds = {
        "animatronic": (AnimatronicFactory._animatronics, Animatronic),
        "dispenser": (DispenserFactory._dispensers, Dispenser),
        "activator": (ActivatorFactory._activators, Activator),
    }
    return {kind: (dict(builtins), PluginLoader.load_plugins(kind, base)) for kind, (builtins, base) in kinds.items()}


def _find_class(registry, kind, name):
    builtins, plugins = registry[kind]
    return builtins.get(name) or plugins.get(name)


# ----- sequence checking against classes, with the player's own rules -----

class _Action:
    """An action as the sequence checker needs to see it: callable, with its arguments but not `self`."""

    def __init__(self, function, strip_self):
        signature = inspect.signature(function)
        parameters = list(signature.parameters.values())
        self.__signature__ = signature.replace(parameters=parameters[1:] if strip_self else parameters)

    def __call__(self, *args, **kwargs):
        raise RuntimeError("a checked action is never run")


class _ClassView:
    """Stands in for a component instance: its public methods, by name, taken from the class."""

    def __init__(self, cls):
        self._cls = cls

    def __getattr__(self, name):
        if name.startswith('_'):
            raise AttributeError(name)
        raw = inspect.getattr_static(self._cls, name)       # raises AttributeError for an unknown name
        function = getattr(self._cls, name)
        if not callable(function):
            return function
        return _Action(function, strip_self=not isinstance(raw, (staticmethod, classmethod)))


def _walk_steps(steps):
    for step in steps if isinstance(steps, list) else []:
        if isinstance(step, dict):
            if 'parallel' in step:
                yield from _walk_steps(step['parallel'])
            else:
                yield step


# ----- the checks -----

def _pin_number(value):
    """17, '17' and 'D17' are all pin 17; anything else is not a pin number."""
    match = re.fullmatch(r"[Dd]?(\d+)", str(value).strip())
    return int(match.group(1)) if match else None


def _check_version(data, findings):
    version = data.get('config_version', 0)
    if isinstance(version, bool) or not isinstance(version, int) or version < 0:
        findings.append(Finding(ERROR, "config_version", f"must be a whole number, got {version!r}"))
    elif version > CONFIG_VERSION:
        findings.append(Finding(ERROR, "config_version", f"{version} is newer than this release reads "
                                f"({CONFIG_VERSION})", "update Goblin Speaks, or restore an older config"))
    elif version < CONFIG_VERSION:
        findings.append(Finding(WARNING, "config_version", f"the file is version {version} and the current "
                                f"format is {CONFIG_VERSION}", "run 'goblin-speaks migrate'"))


def _check_settings(path, spec, settings, findings, extra_known=()):
    if spec.fields is None:
        return
    known = set(spec.defaults) | {"type", "class", "display_name"} | set(extra_known)
    for key in settings:
        if key not in known:
            findings.append(Finding(WARNING, f"{path}.{key}", "is not a setting of this component, and is ignored",
                                    _suggest(key, spec.defaults)))
    if "display_name" in settings and not isinstance(settings["display_name"], str):
        findings.append(Finding(ERROR, f"{path}.display_name", "must be text, the name shown in the web page"))
    for key, default, _ in spec.fields:
        value = settings.get(key)
        if value is None:
            continue
        problem = check_type(default, value)
        if problem is None and key in spec.limits:
            problem = bad_limit(value, spec.limits[key])
        if problem:
            findings.append(Finding(ERROR, f"{path}.{key}", f"{problem}, got {value!r}"))


def _gpio_pins(spec, settings):
    pins = []
    for key in spec.gpio_keys:
        value = settings.get(key)
        value = spec.defaults.get(key) if value is None else value
        for item in value if isinstance(value, (list, tuple)) else [value]:
            number = _pin_number(item)
            if number is not None:
                pins.append((number, key))
    return pins


def _check_components(data, registry, findings, pins):
    components = data.get('components') or {}
    classes = {}
    if not isinstance(components, dict):
        findings.append(Finding(ERROR, "components", "must be a map of names to settings"))
        return classes
    for name, entry in components.items():
        path = f"components.{name}"
        if name in RESERVED_NAMES:
            findings.append(Finding(ERROR, path, f"'{name}' is a name the machine keeps for its sound player",
                                    "give the component another name"))
            continue
        if not isinstance(entry, dict):
            findings.append(Finding(ERROR, path, "needs settings with at least a 'type' and a 'class'"))
            continue
        kind, class_name = entry.get('type'), entry.get('class')
        if not kind:
            findings.append(Finding(ERROR, path, "is missing a 'type'", f"one of: {', '.join(KINDS)}"))
            continue
        if kind not in KINDS:
            findings.append(Finding(ERROR, f"{path}.type", f"'{kind}' is not a component type", _suggest(kind, KINDS)))
            continue
        if not class_name:
            findings.append(Finding(ERROR, path, f"(type {kind}) is missing a 'class'"))
            continue
        cls = _find_class(registry, kind, class_name)
        if cls is None:
            builtins, plugins = registry[kind]
            findings.append(Finding(ERROR, f"{path}.class", f"no {kind} called '{class_name}'",
                                    _suggest(class_name, [*builtins, *plugins]) or
                                    f"available: {', '.join([*builtins, *plugins])}"))
            continue
        classes[name] = cls
        spec = _Spec(cls)
        _check_settings(path, spec, entry, findings, extra_known=("dispense_delay",) if kind == "dispenser" else ())
        pins += [(number, f"{path}.{key}") for number, key in _gpio_pins(spec, entry)]
        channels = [(entry.get(key) if entry.get(key) is not None else spec.defaults.get(key), key)
                    for key in spec.channel_keys]
        seen = {}
        for channel, key in channels:
            if channel in seen:
                findings.append(Finding(ERROR, f"{path}.{key}", f"servo channel {channel} is also used by "
                                        f"{seen[channel]}"))
            seen.setdefault(channel, key)
    return classes


def _check_activators(data, registry, sequences, findings, pins):
    activators = data.get('activators') or {}
    if not isinstance(activators, dict):
        findings.append(Finding(ERROR, "activators", "must be a map of names to settings"))
        return
    for name, entry in activators.items():
        path = f"activators.{name}"
        if not isinstance(entry, dict):
            findings.append(Finding(ERROR, path, "needs settings with at least a 'type' and a 'sequence'"))
            continue
        sequence = entry.get('sequence')
        if not sequence:
            findings.append(Finding(ERROR, path, "is missing a 'sequence'"))
        elif sequence not in sequences:
            findings.append(Finding(ERROR, f"{path}.sequence", f"there is no sequence '{sequence}'",
                                    _suggest(sequence, sequences) or "define it under sequences"))
        kind = entry.get('type') or 'gpiozero_button'
        cls = _find_class(registry, "activator", kind)
        if cls is None:
            builtins, plugins = registry["activator"]
            findings.append(Finding(ERROR, f"{path}.type", f"no activator called '{kind}'",
                                    _suggest(kind, [*builtins, *plugins])))
            continue
        spec = _Spec(cls)
        _check_settings(path, spec, entry, findings, extra_known=("sequence",))
        pins += [(number, f"{path}.{key}") for number, key in _gpio_pins(spec, entry)]


def _banks_and_sounds(data):
    """({bank name: its settings}, sounds folder), for what the audio player will be given."""
    audio = data.get('audio_player') or {}
    banks = audio.get('sound_banks') if isinstance(audio, dict) else None
    banks = banks if isinstance(banks, dict) else {}
    sounds_dir = audio.get('sounds_dir') if isinstance(audio, dict) else None
    return banks, os.path.expanduser(sounds_dir if isinstance(sounds_dir, str) else "~/.goblin-speaks/sounds")


def _check_audio(data, findings):
    audio = data.get('audio_player')
    if audio is None:
        return {}
    if not isinstance(audio, dict):
        findings.append(Finding(ERROR, "audio_player", "must be a map of settings"))
        return {}
    for key in audio:
        if key not in AUDIO_PLAYER_KEYS:
            findings.append(Finding(WARNING, f"audio_player.{key}", "is not a setting, and is ignored",
                                    _suggest(key, AUDIO_PLAYER_KEYS)))
    if audio.get('sounds_dir') is not None and not isinstance(audio['sounds_dir'], str):
        findings.append(Finding(ERROR, "audio_player.sounds_dir", f"must be text, got {audio['sounds_dir']!r}"))
    if audio.get('mouth_tracks') is not None and not isinstance(audio['mouth_tracks'], bool):
        findings.append(Finding(ERROR, "audio_player.mouth_tracks", "must be true or false"))
    from audio.sound_bank import VALID_MODES
    banks, folder = _banks_and_sounds(data)
    counts = {}
    for name, bank in banks.items():
        path = f"audio_player.sound_banks.{name}"
        bank = bank or {}
        if not isinstance(bank, dict):
            findings.append(Finding(ERROR, path, "must be a map of settings, such as {mode: random}"))
            continue
        for key in bank:
            if key not in BANK_KEYS:
                findings.append(Finding(WARNING, f"{path}.{key}", "is not a bank setting, and is ignored",
                                        _suggest(key, BANK_KEYS)))
        if bank.get('mode', 'sequential') not in VALID_MODES:
            findings.append(Finding(ERROR, f"{path}.mode", f"'{bank['mode']}' is not a mode",
                                    f"one of: {', '.join(VALID_MODES)}"))
        if bank.get('mouth_tracks') is not None and not isinstance(bank['mouth_tracks'], bool):
            findings.append(Finding(ERROR, f"{path}.mouth_tracks", "must be true or false"))
        directory = os.path.join(folder, str(name))
        if os.path.isdir(directory):
            counts[name] = sum(1 for f in os.listdir(directory) if f.lower().endswith(SOUND_SUFFIXES))
        else:
            counts[name] = None
    return counts


def sound_banks_of(step):
    """The banks a `sound:` step plays: 'fortune', 'fortune/greeting' or a list of them give the bank names."""
    value = step.get('sound')
    items = value if isinstance(value, list) else [value]
    return [item.partition('/')[0] for item in items if isinstance(item, str)]


def _check_bank_use(data, sequences, counts, findings):
    """Every bank a sequence plays exists, and has sounds."""
    known = set(_banks_and_sounds(data)[0])
    for name, steps in sequences.items():
        for step in _walk_steps(steps):
            if 'sound' not in step:
                continue
            for bank in sound_banks_of(step):
                if bank.startswith('$'):
                    continue
                path = f"sequences.{name}"
                if bank not in known:
                    findings.append(Finding(ERROR, path, f"plays the sound bank '{bank}', which is not defined "
                                            "under audio_player.sound_banks", _suggest(bank, known)))
                elif counts.get(bank) is None:
                    findings.append(Finding(WARNING, path, f"the folder for sound bank '{bank}' does not exist yet",
                                            "it is created empty when the machine starts"))
                elif counts[bank] == 0:
                    findings.append(Finding(WARNING, path, f"plays the sound bank '{bank}', which has no sounds"))


def _check_sequences(data, classes, findings):
    from sequence.player import SequencePlayer
    sequences = data.get('sequences') or {}
    if not isinstance(sequences, dict):
        findings.append(Finding(ERROR, "sequences", "must be a map of names to lists of steps"))
        return {}
    player = object.__new__(SequencePlayer)
    player.components = {name: _ClassView(cls) for name, cls in classes.items()}
    player.audio = object()         # the check needs to know that there is a sound player, not what it does
    for name, steps in sequences.items():
        if not isinstance(steps, list):
            findings.append(Finding(ERROR, f"sequences.{name}", "must be a list of steps"))
            continue
        try:
            player._check(steps)
        except ValueError as error:
            findings.append(Finding(ERROR, f"sequences.{name}", str(error)))
    return sequences


def check_steps(data, steps):
    """Every problem in a list of steps, as [(step label, level, message)], not only the first one: for the sequence
    editor, which marks each step that is wrong. `data` is the rest of the config, as plain dicts. The label is the
    step's place, 1-based: "3", or "2.1" for the first step of the group that is step 2."""
    registry = _registry()
    classes = _check_components(data, registry, [], [])
    player = object.__new__(_sequence_player())
    player.components = {name: _ClassView(cls) for name, cls in classes.items()}
    player.audio = object()
    banks = set(_banks_and_sounds(data)[0])
    problems = []

    def say(label, message, level=ERROR):
        prefix = f"Sequence step {label}: "
        problems.append((label, level, message[len(prefix):] if message.startswith(prefix) else message))

    def visit(step, label, available):
        """The outputs this step makes."""
        if isinstance(step, dict) and isinstance(step.get('parallel'), list) and step['parallel']:
            try:
                player._check_references(step.get('delay'), label, available)
            except ValueError as error:
                say(label, str(error))
            made = set()
            for i, branch in enumerate(step['parallel'], 1):
                made |= visit(branch, f"{label}.{i}", available)
            return made
        try:
            made = player._check_step(step, label, available)
        except ValueError as error:
            say(label, str(error))
            made = {step['output']} if isinstance(step, dict) and step.get('output') else set()
        if isinstance(step, dict) and 'sound' in step:
            for bank in sound_banks_of(step):
                if bank and not bank.startswith('$') and bank not in banks:
                    say(label, f"there is no sound bank '{bank}'", ERROR)
        return made

    if not isinstance(steps, list):
        say("", "a sequence is a list of steps")
        return problems
    available = set()
    for i, step in enumerate(steps, 1):
        available |= visit(step, str(i), available)
    return problems


def _sequence_player():
    from sequence.player import SequencePlayer
    return SequencePlayer


BACKUP_KEYS = ("automatic", "keep", "sounds")
WEB_KEYS = ("enabled", "auth", "bind", "port", "password_hash", "hosts")


def _check_web(web, findings):
    """The settings of the web page. Mistakes here never stop the machine, so most are warnings: the page
    simply does not start, and says why."""
    if web is None:
        return
    if not isinstance(web, dict):
        findings.append(Finding(ERROR, "web", "must be a map of settings"))
        return
    for key in web:
        if key not in WEB_KEYS:
            findings.append(Finding(WARNING, f"web.{key}", "is not a setting, and is ignored", _suggest(key, WEB_KEYS)))
    if 'enabled' in web and not isinstance(web['enabled'], bool):
        findings.append(Finding(ERROR, "web.enabled", "must be true or false"))
    auth = str(web.get('auth', 'none')).strip().lower()
    if auth not in ('none', 'password'):
        findings.append(Finding(ERROR, "web.auth", f"'{web['auth']}' is not a choice", "none or password"))
    elif auth == 'password' and not web.get('password_hash'):
        findings.append(Finding(WARNING, "web.auth", "is 'password' but no password is set, so the web page will not start",
                                "run: goblin-speaks web-password"))
    port = web.get('port', 8080)
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        findings.append(Finding(ERROR, "web.port", "must be a whole number from 1 to 65535"))
    if 'bind' in web and not isinstance(web['bind'], str):
        findings.append(Finding(ERROR, "web.bind", "must be an address such as 0.0.0.0 or 127.0.0.1"))
    if 'hosts' in web and not (isinstance(web['hosts'], list) and all(isinstance(h, str) for h in web['hosts'])):
        findings.append(Finding(ERROR, "web.hosts", "must be a list of names"))


def _check_backup(backup, findings):
    if backup is None:
        return
    if not isinstance(backup, dict):
        findings.append(Finding(ERROR, "backup", "must be a map of settings"))
        return
    for key in backup:
        if key not in BACKUP_KEYS:
            findings.append(Finding(WARNING, f"backup.{key}", "is not a setting, and is ignored", _suggest(key, BACKUP_KEYS)))
    for key in ("automatic", "sounds"):
        if key in backup and not isinstance(backup[key], bool):
            findings.append(Finding(ERROR, f"backup.{key}", "must be true or false"))
    keep = backup.get("keep", 5)
    if isinstance(keep, bool) or not isinstance(keep, int) or not 1 <= keep <= 50:
        findings.append(Finding(ERROR, "backup.keep", "must be a whole number from 1 to 50"))


def _check_other(data, findings):
    update = data.get('update')
    if update is not None:
        if not isinstance(update, dict):
            findings.append(Finding(ERROR, "update", "must be a map of settings"))
        else:
            for key in update:
                if key not in ('channel', 'pin'):
                    findings.append(Finding(WARNING, f"update.{key}", "is not a setting, and is ignored",
                                            _suggest(key, ["channel", "pin"])))
            pin = update.get('pin')
            if pin not in (None, "") and not re.fullmatch(r"v?\d[\w.+~-]*", str(pin).strip()):
                findings.append(Finding(ERROR, "update.pin", f"'{pin}' is not a release name",
                                        "use a name such as v1.2.3, or remove it"))
            channel = str(update.get('channel', 'stable')).strip().lower()
            if channel not in ('stable', 'prerelease'):
                findings.append(Finding(ERROR, "update.channel", f"'{update['channel']}' is not a channel",
                                        "stable or prerelease"))
    _check_web(data.get('web'), findings)
    _check_backup(data.get('backup'), findings)
    plugins = data.get('plugins')
    if plugins is not None:
        if not isinstance(plugins, dict):
            findings.append(Finding(ERROR, "plugins", "must be a map of settings"))
        elif plugins.get('directory') is not None and not isinstance(plugins['directory'], str):
            findings.append(Finding(ERROR, "plugins.directory", "must be text"))


def check_data(data):
    """Every problem in a config given as plain dicts and lists. Errors would stop the machine starting."""
    findings = []
    if not isinstance(data, dict):
        return [Finding(ERROR, "", "the file must hold settings as name: value lines")]
    _check_version(data, findings)
    for key in data:
        if key not in TOP_LEVEL:
            findings.append(Finding(WARNING, str(key), "is not a section of the config, and is ignored",
                                    _suggest(key, TOP_LEVEL)))
    _check_other(data, findings)
    counts = _check_audio(data, findings)
    try:
        registry = _registry()
    except ImportError as error:
        findings.append(Finding(ERROR, "", f"the component code could not be loaded ({error})",
                                "run the check on the machine, where its libraries are installed"))
        return findings
    pins = []
    classes = _check_components(data, registry, findings, pins)
    sequences = _check_sequences(data, classes, findings)
    _check_activators(data, registry, sequences, findings, pins)
    _check_bank_use(data, sequences, counts, findings)
    first = {}
    for number, where in pins:
        if number in first and first[number] != where:
            findings.append(Finding(ERROR, where, f"GPIO {number} is also used by {first[number]}"))
        first.setdefault(number, where)
    return findings


def check_file(path):
    """Read a config file and check it. A file that cannot be read is a finding, not an exception."""
    try:
        with open(path) as handle:
            data = yaml.safe_load(handle)
    except FileNotFoundError:
        return [Finding(ERROR, "", f"{path} does not exist")]
    except yaml.YAMLError as error:
        mark = getattr(error, 'problem_mark', None)
        where = f" at line {mark.line + 1}, column {mark.column + 1}" if mark else ""
        problem = getattr(error, 'problem', None) or str(error)
        return [Finding(ERROR, "", f"{path} is not valid YAML{where}: {problem}")]
    except OSError as error:
        return [Finding(ERROR, "", f"cannot read {path}: {error}")]
    return check_data({} if data is None else data)
