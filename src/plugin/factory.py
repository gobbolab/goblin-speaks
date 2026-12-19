"""What the animatronic, dispenser and activator factories share: pick a built-in class or a plugin by name."""
from config import Config
from .loader import PluginLoader


def create_component(kind, builtins, base_class, type_name=None, config_prefix=None,
                     default_type=None, announce=False):
    """An instance of the class called `type_name`: one of `builtins` ({name: class}), else a plugin of this
    `kind` found by the plugin loader. Without a type name, the config's `<kind>.type` (or `default_type`)."""
    if type_name is None:
        type_name = Config().get(f'{kind}.type', default_type)

    if type_name in builtins:
        if announce:
            print(f"Creating {kind}: {type_name}")
        return builtins[type_name](config_prefix=config_prefix)

    plugins = PluginLoader.load_plugins(kind, base_class)
    if type_name in plugins:
        if announce:
            print(f"Creating {kind} from plugin: {type_name}")
        return plugins[type_name](config_prefix=config_prefix)

    raise ValueError(
        f"Unknown {kind} type: '{type_name}'. "
        f"Built-in: {list(builtins)}. "
        f"Plugins: {list(plugins)}"
    )
