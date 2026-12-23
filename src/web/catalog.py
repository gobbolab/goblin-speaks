"""What the setup pages can offer: the component and activator classes with their settings, and the actions a
sequence step can call on each. Read from the classes, so a plugin is described the same way as a built-in."""
import inspect

import config_check

NOT_ACTIONS = {"test", "test_actions", "status", "config_fields", "config_limits", "shutdown", "start", "seconds_of", "estimate"}
TYPE_NAMES = {int: "int", float: "float", str: "str", bool: "bool", list: "list", dict: "dict"}


def _first_line(text):
    for line in (text or "").strip().splitlines():
        if line.strip():
            return line.strip()
    return ""


def _kind_of(parameter):
    for candidate in (parameter.annotation, type(parameter.default)):
        if candidate in TYPE_NAMES:
            return TYPE_NAMES[candidate]
    return "any"


def actions_of(cls):
    """The public methods a sequence step can call: name, what it does, and its arguments."""
    found = []
    for name, function in inspect.getmembers(cls, callable):
        if name.startswith("_") or name in NOT_ACTIONS:
            continue
        if not (inspect.isfunction(function) or inspect.ismethod(function)):
            continue
        try:
            parameters = list(inspect.signature(function).parameters.values())
        except (TypeError, ValueError):
            continue
        if parameters and parameters[0].name in ("self", "cls"):
            parameters = parameters[1:]
        args = [{"name": p.name, "type": _kind_of(p), "required": p.default is p.empty,
                 "default": None if p.default is p.empty else p.default}
                for p in parameters if p.kind in (p.POSITIONAL_OR_KEYWORD, p.KEYWORD_ONLY)]
        for arg in args:
            try:
                import json
                json.dumps(arg["default"])
            except (TypeError, ValueError):
                arg["default"] = None
        found.append({"name": name, "doc": _first_line(inspect.getdoc(function)), "args": args})
    return found


def lanes_of(cls):
    """The timeline lanes a component wants, from its LANES = {"Mouth": ["lip_sync"], "Arm": [...]}: a list of
    {name, actions}. Only names of real actions are kept; actions in no lane share a lane named for the component."""
    declared = getattr(cls, "LANES", None)
    if not isinstance(declared, dict):
        return []
    have = {a["name"] for a in actions_of(cls)}
    lanes = []
    for name, actions in declared.items():
        if isinstance(actions, (list, tuple)):
            kept = [a for a in actions if a in have]
            if kept:
                lanes.append({"name": str(name), "actions": kept})
    return lanes


def _fields_of(cls, kind):
    spec = config_check._Spec(cls)
    fields = [{"key": key, "default": default, "text": text, "limit": spec.limits.get(key),
               "pin": key in spec.gpio_keys, "channel": key in spec.channel_keys}
              for key, default, text in spec.fields or []]
    if kind == "dispenser" and not any(f["key"] == "dispense_delay" for f in fields):
        fields.append({"key": "dispense_delay", "default": 1.0, "limit": None, "pin": False, "channel": False,
                       "text": "Seconds to wait between items when dispensing several"})
    return fields


def estimates_for(kind, class_name, settings):
    """{action: [shortest, longest] or [shortest, longest, {"repeat": arg, "gap": seconds}]}: how long each action
    of a component takes, from its settings, for the timeline to draw. Only for classes that have an `estimate`."""
    builtins, plugins = config_check._registry().get(kind, ({}, {}))
    cls = {**builtins, **plugins}.get(class_name)
    if cls is None or not hasattr(cls, "estimate"):
        return {}
    spec = config_check._Spec(cls)
    values = {key: default for key, default, _ in spec.fields or []}
    values.update(settings or {})
    out = {}
    for action in actions_of(cls):
        try:
            found = cls.estimate(action["name"], values)
            if found:
                out[action["name"]] = list(found)
        except Exception:                # a setting that is odd must not stop the page loading
            continue
    return out


def classes():
    """{kind: [{class, plugin, doc, fields, actions}]} for animatronics, dispensers and activators."""
    registry = config_check._registry()
    out = {}
    for kind, (builtins, plugins) in registry.items():
        items = []
        for is_plugin, group in ((False, builtins), (True, plugins)):
            for name, cls in sorted(group.items()):
                items.append({"class": name, "plugin": is_plugin,
                              "doc": _first_line(inspect.getdoc(cls)) or _first_line(inspect.getdoc(inspect.getmodule(cls))),
                              "fields": _fields_of(cls, kind), "actions": actions_of(cls) if kind != "activator" else [],
                              "lanes": lanes_of(cls) if kind != "activator" else []})
        out[kind] = items
    return out
