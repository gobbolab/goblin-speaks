"""Components, activators and sequences edited from the web page, so that the config file need not be edited by hand.

Every change goes through one path: edit the config (keeping its comments), check it, refuse if the change adds an
error, save, reload. The checker is the same one `goblin-speaks check` runs."""
import json
import re

import yaml

import config_check
from sequence.player import unknown_lengths
from sequence import timeline
from config_file import ConfigChangedError, ConfigFile, ConfigWriteError, plain
from .controller import WebError
from . import catalog

NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,39}")
SEQUENCE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,39}")
MAX_BLOCKS = 200


class Setup:
    def __init__(self, controller):
        self.c = controller

    # -- reading ---------------------------------------------------------------------------------------
    def _file(self):
        try:
            return ConfigFile(self.c.config_path)
        except Exception as error:
            raise WebError(f"The config file cannot be read: {error}", 500)

    def catalog(self):
        try:
            return {"kinds": catalog.classes()}
        except ImportError as error:
            raise WebError(f"The component code could not be loaded ({error}).", 500)

    def overview(self):
        """The machine's setup as the editors need it: components, activators, sequences."""
        file = self._file()
        data = plain(file.data)
        components = data.get("components") if isinstance(data.get("components"), dict) else {}
        activators = data.get("activators") if isinstance(data.get("activators"), dict) else {}
        sequences = data.get("sequences") if isinstance(data.get("sequences"), dict) else {}
        from .controller import display_name
        return {
            "stamp": file.stamp,
            "components": [{"name": n, "title": display_name(n), "type": (c or {}).get("type"),
                            "class": (c or {}).get("class"), "settings": c or {},
                            "estimates": catalog.estimates_for((c or {}).get("type"), (c or {}).get("class"), c or {}),
                            "used_by": self._used_by(sequences, n)} for n, c in components.items()],
            "activators": [{"name": n, "type": (a or {}).get("type") or "gpiozero_button",
                            "sequence": (a or {}).get("sequence"), "settings": a or {}} for n, a in activators.items()],
            "sequences": sequences,
            "banks": sorted(((data.get("audio_player") or {}).get("sound_banks") or {}).keys()),
        }

    @staticmethod
    def _used_by(sequences, component):
        return sorted(n for n, q in sequences.items() if component in timeline.components_of(q))

    # -- the one way to change things ------------------------------------------------------------------
    def _change(self, mutate, expected=None):
        """Apply mutate(file, data) to the config, refuse if that adds an error, save, reload."""
        with self.c.exclusive():
            self.c._guard()
            self.c._hardware_free("changing the setup")
            file = self._file()
            if expected is not None and expected != file.stamp:
                raise WebError("The config file changed since this page read it. Reload the page first.", 409)
            before = config_check.check_data(plain(file.data), self.c.sound_lengths())
            mutate(file, plain(file.data))
            file.dirty = True
            after = config_check.check_data(plain(file.data), self.c.sound_lengths())
            new = [f for f in config_check.errors_in(after) if f not in before]
            if new:
                raise WebError("That would leave the config with a problem: " + "; ".join(str(f.message) for f in new[:3]),
                               400, {"findings": [{"level": f.level, "path": f.path, "text": f.message} for f in new]})
            self._must_parse(file)
            try:
                backup = file.save()
            except ConfigChangedError as error:
                raise WebError(str(error), 409)
            except ConfigWriteError as error:
                raise WebError(str(error), 500)
            return self.c.reload(backup)

    @staticmethod
    def _must_parse(file):
        """The text that would be written must be valid YAML (the round-trip writer can, rarely, produce a broken file)."""
        import io
        from config_file import _round_trip
        buffer = io.StringIO()
        try:
            _round_trip().dump(file.data, buffer)
            yaml.safe_load(buffer.getvalue())
        except Exception as error:
            raise WebError("That change cannot be written without breaking the file's layout, so nothing was changed. "
                           f"Edit it in the Config file page instead. ({type(error).__name__})", 400)

    @staticmethod
    def _name(name, what, pattern=NAME):
        name = str(name or "").strip()
        if not pattern.fullmatch(name):
            raise WebError(f"{what} must start with a letter and use only letters, digits and _ (up to 40).")
        return name

    @staticmethod
    def _settings(values):
        if values is None:
            return {}
        if not isinstance(values, dict):
            raise WebError("The settings must be a map of names to values.")
        return {str(k): v for k, v in values.items() if v is not None}

    @staticmethod
    def _rename_key(section, old, new):
        position = list(section.keys()).index(old)         # it keeps its place in the file
        value = section[old]
        section.insert(position, new, value)
        del section[old]

    # -- components ------------------------------------------------------------------------------------
    def add_component(self, name, kind, class_name, values):
        name = self._name(name, "The name")
        if name in config_check.RESERVED_NAMES:
            raise WebError(f"'{name}' is kept for the sound player. Choose another name.")
        if kind not in ("animatronic", "dispenser"):
            raise WebError("A component is an animatronic or a dispenser.")
        settings = self._settings(values)
        for key in ("type", "class"):
            settings.pop(key, None)

        def mutate(file, data):
            if name in (data.get("components") or {}):
                raise WebError(f"There is already a component called '{name}'.", 409)
            file.set("components", name, {"type": kind, "class": str(class_name), **settings})
        return self._change(mutate)

    def remove_component(self, name):
        def mutate(file, data):
            if name not in (data.get("components") or {}):
                raise WebError(f"There is no component '{name}'.", 404)
            users = self._used_by(data.get("sequences") or {}, name)
            if users:
                raise WebError(f"The sequence{'s' if len(users) > 1 else ''} {', '.join(users)} still "
                               f"{'use' if len(users) > 1 else 'uses'} '{name}'. Change that first.", 409)
            file.unset("components", name)
        return self._change(mutate)

    def rename_component(self, name, new_name):
        new_name = self._name(new_name, "The new name")
        if new_name in config_check.RESERVED_NAMES:
            raise WebError(f"'{new_name}' is kept for the sound player. Choose another name.")

        def mutate(file, data):
            section = file._section("components")
            if name not in section:
                raise WebError(f"There is no component '{name}'.", 404)
            if new_name in section:
                raise WebError(f"There is already a component called '{new_name}'.", 409)
            self._rename_key(section, name, new_name)
            for sequence in (file.data.get("sequences") or {}).values():
                timeline.rename_component(sequence, name, new_name)
        return self._change(mutate)

    # -- activators ------------------------------------------------------------------------------------
    def add_activator(self, name, class_name, sequence, values):
        name = self._name(name, "The name")
        settings = self._settings(values)
        for key in ("type", "sequence"):
            settings.pop(key, None)

        def mutate(file, data):
            if name in (data.get("activators") or {}):
                raise WebError(f"There is already an activator called '{name}'.", 409)
            file.set("activators", name, {"type": str(class_name), "sequence": str(sequence or ""), **settings})
        return self._change(mutate)

    def update_activator(self, name, sequence, values, reset):
        settings = self._settings(values)

        def mutate(file, data):
            if name not in (data.get("activators") or {}):
                raise WebError(f"There is no activator '{name}'.", 404)
            if sequence:
                file.set(f"activators.{name}", "sequence", str(sequence))
            for key, value in settings.items():
                if key not in ("type", "sequence"):
                    file.set(f"activators.{name}", key, value)
            for key in reset or []:
                if key not in ("type", "sequence"):
                    file.unset(f"activators.{name}", key)
        return self._change(mutate)

    def remove_activator(self, name):
        def mutate(file, data):
            if name not in (data.get("activators") or {}):
                raise WebError(f"There is no activator '{name}'.", 404)
            file.unset("activators", name)
        return self._change(mutate)

    # -- sequences -------------------------------------------------------------------------------------
    def _sequence(self, sequence):
        """A sequence from the page: the right shape, a sensible size, and only plain JSON values."""
        if not isinstance(sequence, dict):
            raise WebError("A sequence has 'sounds' and 'blocks'.")
        blocks, sounds = sequence.get("blocks") or [], sequence.get("sounds") or []
        if not isinstance(blocks, list) or not isinstance(sounds, (list, str)):
            raise WebError("'sounds' and 'blocks' must be lists.")
        if len(blocks) > MAX_BLOCKS or len(sounds) > MAX_BLOCKS:
            raise WebError(f"A sequence has up to {MAX_BLOCKS} sounds and {MAX_BLOCKS} blocks.")
        if not all(isinstance(block, dict) for block in blocks):
            raise WebError("Every block must be a map of fields.")
        try:
            return json.loads(json.dumps(sequence))        # only plain JSON values (no dates or binary from YAML)
        except (TypeError, ValueError, RecursionError):
            raise WebError("A sequence may only hold text, numbers, true/false and lists or maps of them.")

    def check(self, sequence):
        """Every problem in the sequence, each with the block it belongs to."""
        sequence = self._sequence(sequence)
        data = plain(self._file().data)
        try:
            problems = config_check.check_sequence(data, sequence, self.c.sound_lengths() or unknown_lengths)
        except ImportError as error:
            raise WebError(f"The component code could not be loaded ({error}).", 500)
        return {"findings": [{"block": where, "level": level, "text": text} for where, level, text in problems]}

    def save_sequence(self, name, sequence, create=False, stamp=None):
        name = self._name(name, "The name", SEQUENCE_NAME)
        sequence = self._sequence(sequence)

        def mutate(file, data):
            exists = name in (data.get("sequences") or {})
            if create and exists:
                raise WebError(f"There is already a sequence called '{name}'.", 409)
            if not create and not exists:
                raise WebError(f"There is no sequence '{name}'.", 404)
            file.set("sequences", name, sequence)
        return self._change(mutate, expected=stamp)

    def rename_sequence(self, name, new_name):
        new_name = self._name(new_name, "The new name", SEQUENCE_NAME)

        def mutate(file, data):
            section = file._section("sequences")
            if name not in section:
                raise WebError(f"There is no sequence '{name}'.", 404)
            if new_name in section:
                raise WebError(f"There is already a sequence called '{new_name}'.", 409)
            self._rename_key(section, name, new_name)
            for activator in (file.data.get("activators") or {}).values():
                if isinstance(activator, dict) and activator.get("sequence") == name:
                    activator["sequence"] = new_name
        return self._change(mutate)

    def delete_sequence(self, name):
        def mutate(file, data):
            if name not in (data.get("sequences") or {}):
                raise WebError(f"There is no sequence '{name}'.", 404)
            users = sorted(n for n, a in (data.get("activators") or {}).items()
                           if isinstance(a, dict) and a.get("sequence") == name)
            if users:
                raise WebError(f"The activator{'s' if len(users) > 1 else ''} {', '.join(users)} still "
                               f"{'play' if len(users) > 1 else 'plays'} '{name}'. Change that first.", 409)
            file.unset("sequences", name)
        return self._change(mutate)

    # -- trying and exchanging sequences ---------------------------------------------------------------
    def to_yaml(self, sequence):
        return {"text": yaml.safe_dump(self._sequence(sequence), sort_keys=False, default_flow_style=None, width=100)}

    def from_yaml(self, text):
        try:
            value = yaml.safe_load(str(text or "")) if str(text or "").strip() else {}
        except yaml.YAMLError as error:
            raise WebError(f"That is not valid YAML: {error}")
        if isinstance(value, dict) and len(value) == 1 and not set(value) & set(timeline.SEQUENCE_KEYS):
            value = next(iter(value.values()))              # a pasted `name: ...` is taken as the sequence
        try:
            value = timeline.load(value)
        except ValueError as error:
            raise WebError(str(error))
        return {"sequence": self._sequence(value)}
