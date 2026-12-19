"""Read a component's settings from the config, checked against the types of their defaults and their limits."""
from config import Config
from config_file import check_type


def _bad_limit(value, spec):
    """What is wrong with value (a number, or a list of them) under spec = (low, high[, whole]), or None."""
    low, high, *rest = spec
    whole = bool(rest and rest[0])
    many = isinstance(value, (list, tuple))
    kind = ("whole numbers" if many else "a whole number") if whole else ("numbers" if many else "a number")
    for item in (value if many else [value]):
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            return f"must be {kind}"
        if (whole and item != int(item)) or not low <= item <= high:
            return f"must be {kind} from {low:g} to {high:g}"
    return None


def load_settings(prefix, fields, limits=None):
    """{key: value} for every (key, default, description) in fields, read from <prefix>.<key>.

    limits: {key: (low, high)} or (low, high, True) when the value must be a whole number. For a setting
    that is a list, each item is held to the limit.

    A setting that is missing or blank gets its default. A value of the wrong kind, such as text where a
    number belongs, or one outside its limits, raises a ValueError that names the setting, now and not in
    the middle of a sequence."""
    config = Config()
    values = {}
    for key, default, _ in fields:
        value = config.get(f"{prefix}.{key}", default)
        problem = check_type(default, value)
        if problem is None and key in (limits or {}):
            problem = _bad_limit(value, limits[key])
        if problem:
            raise ValueError(f"Config setting {prefix}.{key}: {problem}, got {value!r}")
        values[key] = value
    return values
