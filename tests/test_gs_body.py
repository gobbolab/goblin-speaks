import sys
import types

import pytest

sys.modules.setdefault("pygame", types.ModuleType("pygame"))

from animatronic import gs_body
from audio.audio_player import PlayedSequence


@pytest.fixture
def body(monkeypatch):
    class Kit:
        def __init__(self, channels):
            self.servo = {i: object() for i in range(16)}
    monkeypatch.setattr(gs_body, "ServoKit", Kit)
    from src.config import Config
    Config._instance = object.__new__(Config)
    Config._instance._config = {}
    ran = []
    monkeypatch.setattr(gs_body.GSBody, "_GSBody__animate_mouth", lambda self, d: ran.append(("mouth", d)))
    monkeypatch.setattr(gs_body.GSBody, "_GSBody__animate_arm", lambda self, d: ran.append(("arm", d)))
    try:
        instance = gs_body.GSBody(config_prefix="components.x")
        instance.ran = ran
        yield instance
    finally:
        Config._instance = None


@pytest.mark.parametrize("call", [
    lambda body: body.animate(PlayedSequence(4.5, {"pre": 0.0})),     # the audio result
    lambda body: body.animate(4.5),                                    # plain seconds
    lambda body: body.animate(audio_data=4.5),
    lambda body: body.animate(duration=4.5),                           # the old argument name
])
def test_animate_runs_for_the_length_of_the_audio(body, call):
    call(body)
    assert sorted(body.ran) == [("arm", 4.5), ("mouth", 4.5)]


def test_animate_needs_something_to_go_on(body):
    with pytest.raises(ValueError, match="audio_data"):
        body.animate()
