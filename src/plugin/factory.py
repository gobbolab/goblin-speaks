"""What the animatronic, dispenser and activator factories share: pick a built-in class or a plugin by name."""
from config import Config
from .loader import PluginLoader


def shut_down_quietly(things):
    """Call shutdown() on each of these that has one, ignoring errors: for tidying up after a load that failed
    part way, so that what it did build lets go of its pins before anything tries again."""
    for thing in things:
        shutdown = getattr(thing, 'shutdown', None)
        if shutdown is not None:
            try:
                shutdown()
            except Exception as error:
                print(f"  (could not shut down {type(thing).__name__}: {error})")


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
