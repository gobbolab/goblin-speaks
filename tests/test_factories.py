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


class Holder:
    """Stands for a component that holds pins until it is shut down."""
    instances = []

    def __init__(self, config_prefix=None):
        self.closed = False
        Holder.instances.append(self)

    def shutdown(self):
        self.closed = True


def test_a_failed_load_lets_go_of_what_it_had_already_built(monkeypatch):
    import component_factory
    Holder.instances = []

    def make(cls, config_prefix=None):
        if cls == "broken":
            raise RuntimeError("no such pin")
        return Holder()

    class Fake:
        create = staticmethod(make)
    monkeypatch.setitem(component_factory._FACTORY_MAP, "dispenser", Fake)
    use({"components": {"a": {"type": "dispenser", "class": "ok"}, "b": {"type": "dispenser", "class": "ok"},
                        "c": {"type": "dispenser", "class": "broken"}}})
    with pytest.raises(RuntimeError, match="no such pin"):
        ComponentFactory.create_all()
    assert len(Holder.instances) == 2 and all(h.closed for h in Holder.instances)


def test_load_player_releases_everything_when_the_sequences_do_not_match(monkeypatch):
    import main
    import audio
    import sequence
    import activator
    import component_factory
    button, body = Holder(), Holder()
    monkeypatch.setattr(activator.ActivatorFactory, "create_all", staticmethod(lambda: [(button, "nope")]))
    monkeypatch.setattr(component_factory.ComponentFactory, "create_all", staticmethod(lambda: {"body": body}))
    monkeypatch.setattr(audio, "AudioPlayer", lambda: Holder())

    def refuse(components, activators, plays=None, audio=None):
        raise ValueError("Activator references unknown sequence 'nope'")
    monkeypatch.setattr(sequence, "SequencePlayer", refuse)
    with pytest.raises(ValueError, match="unknown sequence"):
        main.load_player()
    assert button.closed and body.closed
