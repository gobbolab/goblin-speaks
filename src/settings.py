"""Read a component's settings from the config, checked against the types of their defaults."""
from config import Config
from config_file import check_type


def load_settings(prefix, fields):
    """{key: value} for every (key, default, description) in fields, read from <prefix>.<key>.

    A setting that is missing or blank gets its default. A value of the wrong kind, such as text where a
    number belongs, raises a ValueError that names the setting, now and not in the middle of a sequence."""
    config = Config()
    values = {}
    for key, default, _ in fields:
        value = config.get(f"{prefix}.{key}", default)
        problem = check_type(default, value)
        if problem:
            raise ValueError(f"Config setting {prefix}.{key}: {problem}, got {value!r}")
        values[key] = value
    return values
