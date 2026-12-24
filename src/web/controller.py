"""What the web page can do, as plain methods that return JSON-ready data. No HTTP in here.

The menu has its own copy of the reload-and-restore logic in tui/app.py; it was not moved onto this class."""
import contextlib
import gc
import threading
import time

import config as config_module
from config_check import check_data, errors_in
from config_file import ConfigChangedError, ConfigFile, ConfigWriteError, check_type, fingerprint, save_text, show_value
from settings import bad_limit
from test_actions import (SOUNDS, config_prefix, Action, AdjustAction, BrowseSoundsAction, ConfigAction, LipSyncAction,
                          MouthEditorAction, SequenceAction, build_entries, status_of)
from tui.servo_screen import ServoJog

HIDDEN = {'type', 'class'}      # these choose the component, so they are not edited as settings


class WebError(Exception):
    def __init__(self, message, status=400, extra=None):
        super().__init__(message)
        self.status = status
        self.extra = extra or {}        # more fields for the answer, such as the findings of a check


def tidy_name(name):
    """card_dispenser -> Card Dispenser: the name shown when the config gives none."""
    return " ".join(part.capitalize() if part.islower() else part for part in str(name).replace("_", " ").split())


def display_name(name):
    """The component's display_name setting, else its tidied name."""
    prefix = config_prefix(name)
    try:
        shown = config_module.Config().get(f"{prefix}.display_name")
    except Exception:
        shown = None
    return str(shown).strip() if isinstance(shown, str) and shown.strip() else tidy_name(name)


def kind_of(action):
    for cls, kind in ((AdjustAction, "servo"), (BrowseSoundsAction, "browse"), (LipSyncAction, "lipsync"),
                      (MouthEditorAction, "mouth"), (ConfigAction, "config"), (SequenceAction, "sequence")):
        if isinstance(action, cls):
            return kind
    return "terminal" if action.interactive else "run"


class Controller:
    def __init__(self, get_player, reloader, config_path=None):
        self._get_player = get_player
        self._reloader = reloader
        self.config_path = config_path
        self.lock = threading.RLock()
        self._change = threading.RLock()    # held while the config or the components are being changed
        self.reloading = False
        self._current = None            # (label, stop event) of the action running in the background
        self._entries = None
        self._entries_for = None

    # -- reading ---------------------------------------------------------------------------------------
    @property
    def player(self):
        return self._get_player()

    def sound_lengths(self):
        """(shortest, longest) seconds for a sound ref, from the sounds the machine has loaded, if any."""
        return getattr(getattr(self.player, "audio", None), "lengths", None)      # None with nothing loaded

    @property
    def entries(self):
        player = self.player
        if self._entries_for is not player:
            self._entries, self._entries_for = build_entries(player, "web"), player
        return self._entries

    def state(self):
        player = self.player
        return {
            "title": str(config_module.Config().get("web.title", "") or ""),     # tells machines on one network apart
            "busy": self._current[0] if self._current else None,
            "playing": player.running,
            "reloading": self.reloading,
            "problem": getattr(player, "problem", None),      # set when the config is wrong and nothing is loaded
            "status": player.status() if hasattr(player, "status") else "",
            "entries": [{"name": label, "title": label if label == "Sequences" else "Sounds" if label == SOUNDS else display_name(label), "status": status_of(component) if component is not None else "",
                         "actions": [{"label": a.label, "kind": kind_of(a), "stoppable": a.stoppable}
                                     for a in actions]}
                        for label, component, actions in self.entries],
        }

    def _entry(self, name):
        for entry in self.entries:
            if entry[0] == name:
                return entry
        raise WebError(f"There is no '{name}'.", 404)

    def _action(self, name, index, *kinds):
        entry = self._entry(name)
        try:
            action = entry[2][int(index)]
        except (IndexError, ValueError, TypeError):
            raise WebError("There is no such action.", 404)
        if kinds and kind_of(action) not in kinds:
            raise WebError(f"'{action.label}' is not that kind of action.")
        return entry, action

    @contextlib.contextmanager
    def exclusive(self):
        """Only one change to the config or the components at a time; a second one is told to wait."""
        if not self._change.acquire(blocking=False):
            raise WebError("Another change is being applied; try again in a moment.", 409)
        try:
            yield
        finally:
            self._change.release()

    # -- running things --------------------------------------------------------------------------------
    def _guard(self):
        if self.reloading:
            raise WebError("The components are reloading; try again in a moment.", 409)

    def _hardware_free(self, what="this"):
        if self._current is not None:
            raise WebError(f"Busy with '{self._current[0]}'. Stop it first.", 409)
        if self.player.running:
            raise WebError(f"The sequence '{self.player.running}' is playing, and {what} would use the same "
                           "hardware. Wait for it to end.", 409)

    def run_action(self, name, index):
        self._guard()
        entry, action = self._action(name, index)
        kind = kind_of(action)
        if kind in ("servo", "browse", "lipsync", "mouth", "config"):
            raise WebError(f"'{action.label}' has its own page.")
        if kind == "terminal":
            raise WebError(f"'{action.label}' needs a terminal. Run it from 'goblin-speaks menu'.")
        if kind == "sequence":
            self._start(action, allow_parallel=True)
        else:
            self._hardware_free()
            self._start(action)
        return {"ok": True}

    def _start(self, action, allow_parallel=False):
        with self.lock:
            if not allow_parallel and self._current is not None:
                raise WebError(f"Busy with '{self._current[0]}'. Stop it first.", 409)
            stop = threading.Event()
            token = (action.label, stop)
            if not allow_parallel:      # a sequence is tracked by the player, which ignores a second trigger
                self._current = token
        print(f"> {action.label}")

        def work():
            try:
                action.func(stop) if action.stoppable else action.func()
            except Exception as error:      # a failing component must not take the page down
                print(f"Error: {type(error).__name__}: {error}")
            finally:
                print(f"< {action.label} finished")
                with self.lock:
                    if self._current is token:
                        self._current = None
        threading.Thread(target=work, daemon=True, name="web-action").start()

    def run_draft(self, sequence):
        """Try a sequence that is not saved (from the sequence editor). Checked first; runs in the background."""
        self._guard()
        if not isinstance(sequence, dict) or not (sequence.get("sounds") or sequence.get("blocks")):
            raise WebError("There is nothing to run.")
        self._hardware_free("trying this sequence")
        player = self.player
        try:
            player._check(sequence)
        except ValueError as error:
            raise WebError(str(error))
        self._start(Action("Try the sequence", lambda: player.run_draft(sequence)))
        return {"ok": True}

    def stop(self):
        """Stop what is running, a sequence that is playing, and any sound."""
        current = self._current
        if current is not None:
            current[1].set()
        stop_sequence = getattr(self.player, "stop_current", None)
        if stop_sequence is not None:
            stop_sequence()
        audio = getattr(self.player, "audio", None)
        if audio is not None and hasattr(audio, "stop"):
            audio.stop()
        return {"ok": True}

    def shutdown_wait(self, seconds=10):
        """Stop the running action and wait for it to end, before the components are rebuilt."""
        if self._current is not None:
            self._current[1].set()
        end = time.monotonic() + seconds
        while self._current is not None and time.monotonic() < end:
            time.sleep(0.1)

    # -- settings --------------------------------------------------------------------------------------
    def _component_settings(self, name):
        for label, component, actions in self.entries:
            if label == name:
                for candidate in actions:
                    if isinstance(candidate, ConfigAction):
                        return candidate
        raise WebError(f"There is nothing to configure for '{name}'.", 404)

    def component_config(self, name):
        action = self._component_settings(name)
        try:
            current = ConfigFile(self.config_path).values(action.prefix)
        except Exception as error:
            raise WebError(f"The config file cannot be read: {error}", 500)
        rows = [] if name == SOUNDS else [{"key": "display_name", "default": tidy_name(name),
                 "text": "Name shown in the menu and web page", "value": current.get("display_name"),
                 "set": "display_name" in current, "limit": None}]
        rows += [{"key": key, "default": default, "text": text, "value": current.get(key),
                  "set": key in current, "limit": action.limits.get(key)}
                 for key, default, text in action.fields]
        known = {key for key, _, _ in action.fields} | ({"display_name"} if name != SOUNDS else set())
        rows += [{"key": key, "default": None, "text": "(not a known setting for this component)", "value": value,
                  "set": True, "limit": None} for key, value in current.items() if key not in known | HIDDEN]
        return {"name": name, "prefix": action.prefix, "settings": rows}

    def save_component_config(self, name, values, reset=()):
        with self.exclusive():
            return self._save_component_config(name, values, reset)

    def _save_component_config(self, name, values, reset):
        """values: {key: new value}; reset: keys to take out of the file so the default applies."""
        self._guard()
        action = self._component_settings(name)
        defaults = {key: default for key, default, _ in action.fields}
        if name == SOUNDS:
            if "display_name" in values:
                raise WebError("The sounds have no display_name.")
        else:
            defaults["display_name"] = ""
        reset = list(reset)
        if isinstance(values.get("display_name"), str) and not values["display_name"].strip():
            values = {k: v for k, v in values.items() if k != "display_name"}
            reset.append("display_name")            # an empty name means: use the tidied default
        for key, value in values.items():
            problem = check_type(defaults.get(key), value)
            if problem is None and key in action.limits:
                problem = bad_limit(value, action.limits[key])
            if problem:
                raise WebError(f"{key}: {problem}")
        try:
            file = ConfigFile(self.config_path)
            for key, value in values.items():
                file.set(action.prefix, key, value)
            for key in reset:
                file.unset(action.prefix, key)
            backup = file.save()
        except (ConfigWriteError, Exception) as error:
            raise WebError(f"Could not save: {error}", 500)
        return self.reload(backup)

    def config_text(self):
        path = self.config_path or config_module.CONFIG_PATH
        try:
            return {"text": path.read_text(), "path": str(path), "stamp": fingerprint(path)}
        except OSError as error:
            raise WebError(f"Cannot read {path}: {error}", 500)

    def check_text(self, text):
        """The findings for a config typed on the page."""
        import yaml
        try:
            data = yaml.safe_load(text)
        except yaml.YAMLError as error:
            return {"ok": False, "findings": [{"level": "error", "text": f"Not valid YAML: {error}"}]}
        findings = check_data(data, self.sound_lengths()) if data is not None else []
        return {"ok": not errors_in(findings), "findings": [{"level": f.level, "text": str(f)} for f in findings]}

    def save_config_text(self, text, stamp=None):
        with self.exclusive():
            return self._save_config_text(text, stamp)

    def _save_config_text(self, text, stamp):
        self._guard()
        checked = self.check_text(text)
        if not checked["ok"]:
            raise WebError("The config has errors, so it was not saved:\n" +
                           "\n".join(f["text"] for f in checked["findings"] if f["level"] == "error"))
        path = self.config_path or config_module.CONFIG_PATH
        try:
            backup = save_text(path, text, expected=stamp)
        except ConfigChangedError as error:
            raise WebError(str(error), 409)
        except ConfigWriteError as error:
            raise WebError(str(error), 500)
        return self.reload(backup)

    # -- servo -----------------------------------------------------------------------------------------
    def servo_info(self, name, index):
        self._guard()
        entry, action = self._action(name, index, "servo")
        self._hardware_free("moving the servo")
        try:
            jog = ServoJog(action.servo, action.base_angle, action.marks)
        except Exception as error:
            raise WebError(f"Could not reach the servo: {type(error).__name__}: {error}", 500)
        return {"title": action.title, "angle": jog.angle, "top": jog.top, "sent": jog.sent,
                "channel": action.channel, "marks": [{"key": k, "name": n, "config_key": c, "current": v}
                                                     for k, n, c, v in action.marks]}

    def servo_go(self, name, index, angle):
        self._guard()
        entry, action = self._action(name, index, "servo")
        self._hardware_free("moving the servo")
        if isinstance(angle, bool) or not isinstance(angle, (int, float)):
            raise WebError("The angle must be a number.")
        try:
            jog = ServoJog(action.servo, action.base_angle, action.marks)
            jog.go_to(angle)
        except Exception as error:
            raise WebError(f"Could not move the servo: {type(error).__name__}: {error}", 500)
        return {"angle": jog.angle}

    def servo_save(self, name, index, marked):
        with self.exclusive():
            return self._servo_save(name, index, marked)

    def _servo_save(self, name, index, marked):
        self._guard()
        entry, action = self._action(name, index, "servo")
        allowed = {config_key for _, _, config_key, _ in action.marks}
        if not isinstance(marked, dict) or not marked or set(marked) - allowed:
            raise WebError("Nothing valid to save.")
        values = {}
        for key, angle in marked.items():
            if isinstance(angle, bool) or not isinstance(angle, (int, float)) or not 0 <= angle <= 270:
                raise WebError(f"{key}: the angle must be a number from 0 to 270.")
            values[key] = int(round(angle))
        prefix = config_prefix(name)
        try:
            file = ConfigFile(self.config_path)
            for key, value in values.items():
                file.set(prefix, key, value)
            backup = file.save()
        except Exception as error:
            raise WebError(f"Could not save: {error}", 500)
        return self.reload(backup)

    # -- reloading -------------------------------------------------------------------------------------
    def reload(self, backup=None):
        """Rebuild the components from the saved config. If that fails, put `backup` back and try once more."""
        import shutil
        with self.exclusive():
            return self._reload(backup, shutil)

    def _reload(self, backup, shutil):
        with self.lock:
            self.reloading = True
        try:
            self.shutdown_wait()
            old = self.player
            if getattr(old, "problem", None):
                backup = None       # there is no working config to go back to: keep what was saved
            player, failure = self._try_reload(old)
            if player is not None:
                self._entries_for = None
                print("Settings saved and reloaded. The new settings are in use.")
                return {"ok": True, "message": "Saved. The new settings are in use."}
            print(f"Reload failed: {failure}")
            if backup:
                try:
                    shutil.copy2(backup, self.config_path or config_module.CONFIG_PATH)
                except OSError as error:
                    raise WebError(f"Reload failed ({failure}) and the previous config could not be put back: "
                                   f"{error}", 500)
                print("Restoring the previous config and reloading it...")
                gc.collect()        # anything half-built by the failed attempt gives its pins up
                player, again = self._try_reload(old)
                self._entries_for = None
                if player is not None:
                    raise WebError(f"The new settings did not load, so the previous config was put back: {failure}")
                raise WebError(f"Reload failed twice. The machine has nothing loaded: {again}", 500)
            raise WebError(f"The settings were saved but did not load: {failure}", 500)
        finally:
            self.reloading = False

    def _try_reload(self, old):
        try:
            return self._reloader(old), None
        except Exception as error:
            return None, f"{type(error).__name__}: {error}"
