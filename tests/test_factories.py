import pytest

import config
from animatronic import AnimatronicFactory
from component_factory import ComponentFactory
from dispenser import DispenserFactory
from activator import ActivatorFactory


def use(values):
    config.Config._instance = object.__new__(config.Config)
    config.Config._instance._config = values


@pytest.fixture(autouse=True)
def reset():
    yield
    config.Config._instance = None


@pytest.mark.parametrize("factory, kind", [(AnimatronicFactory, "animatronic"), (DispenserFactory, "dispenser"),
                                           (ActivatorFactory, "activator")])
def test_an_unknown_type_lists_what_is_available(factory, kind, tmp_path):
    use({"plugins": {"directory": str(tmp_path)}})
    with pytest.raises(ValueError, match=rf"Unknown {kind} type: 'nope'. Built-in: \[.*\]. Plugins: \[\]"):
        factory.create("nope")


def test_a_plugin_is_found_by_its_file_name(tmp_path):
    folder = tmp_path / "dispenser"
    folder.mkdir()
    (folder / "mine.py").write_text(
        "class Mine(Dispenser):\n"
        "    def __init__(self, config_prefix=None): self.prefix = config_prefix\n"
        "    def _dispense_one(self): pass\n")
    use({"plugins": {"directory": str(tmp_path)}})
    from plugin import PluginLoader
    PluginLoader.reload()
    try:
        made = DispenserFactory.create("mine", config_prefix="components.x")
    finally:
        PluginLoader.reload()
    assert type(made).__name__ == "Mine" and made.prefix == "components.x"


def test_a_component_with_no_settings_is_explained_not_a_crash():
    use({"components": {"body": None}})
    with pytest.raises(ValueError, match="Component 'body' needs settings"):
        ComponentFactory.create_all()
    use({"activators": {"coin": None}})
    with pytest.raises(ValueError, match="Activator 'coin' needs settings"):
        ActivatorFactory.create_all()
