"""When the config is wrong, the machine still starts, with nothing loaded: no activators, components or sounds.
The web page runs as usual, so the config can be fixed there; saving it loads the machine."""
import re

import yaml

import config


class IdlePlayer:
    """Stands where the SequencePlayer would, and runs nothing."""
    sequence_names = []
    components = {}
    activators = []
    audio = None
    plays = None
    running = None

    def __init__(self, problem):
        self.problem = problem      # why nothing is loaded, for the page to show

    def status(self):
        return ""

    def _check(self, sequence):
        raise ValueError(f"Nothing can run until the config is fixed: {self.problem}")

    def stop_current(self):
        pass

    def shutdown(self):
        pass


def keep_web_protected():
    """Make sure the page would come up with the protection the config asks for, or raise ValueError so that it
    does not come up at all."""
    try:
        with open(config.CONFIG_PATH) as handle:
            text = handle.read()
    except (OSError, UnicodeDecodeError) as error:
        raise ValueError(f"the config cannot be read ({error})")
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        data = None
    readable = isinstance(data, dict)
    web = data.get("web") if readable else _web_section(text)
    if web is None:
        web = {}
    if not isinstance(web, dict) or str(web.get("auth", "none")).strip().lower() not in ("none", "password"):
        raise ValueError("its web settings cannot be understood")
    if not readable:
        uncommented = re.sub(r"(?m)(^|\s)#.*$", "", text)
        if "password" in uncommented and str(web.get("auth", "")).strip().lower() != "password":
            raise ValueError("it mentions a password, and the web settings cannot be read")
    # What the page reads of the config from here on: only its own settings, if the rest cannot be read
    stand_in = object.__new__(config.Config)
    stand_in._config = data if readable else {"web": web}
    config.Config._instance = stand_in


def _web_section(text):
    """The `web:` settings of a file that is not valid YAML as a whole."""
    found = re.search(r"(?m)^web[ \t]*:.*(?:\n(?:[ \t]+.*|#.*|[ \t]*))*", text)
    if not found:
        if re.search(r"""(?m)^[^#\n]*\bweb["']?[ \t]*:""", text):
            raise ValueError("its web settings cannot be read")
        return None
    try:
        return yaml.safe_load(found.group(0))["web"]
    except (yaml.YAMLError, TypeError, KeyError):
        raise ValueError("its web settings cannot be read")
