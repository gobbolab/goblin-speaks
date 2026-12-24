"""Run the dispenser code without a Raspberry Pi."""
import os
import sys
import types
from pathlib import Path

os.environ["GPIOZERO_PIN_FACTORY"] = "mock"

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

# Importing the dispenser package also imports modules that need Pi hardware.
for name in ("board", "digitalio", "adafruit_servokit"):
    sys.modules[name] = types.ModuleType(name)
sys.modules["board"].D17 = sys.modules["board"].D18 = None
sys.modules["board"].D27 = sys.modules["board"].D22 = None
sys.modules["adafruit_servokit"].ServoKit = object


import pytest


@pytest.fixture(autouse=True)
def _private_data_folders(tmp_path, monkeypatch):
    """A test run never touches the machine's real data, backup or cache folders."""
    monkeypatch.setattr("config.CONFIG_PATH", tmp_path / "_etc" / "config.yml")    # a missing one is created
    monkeypatch.setenv("GOBLIN_DATA_DIR", str(tmp_path / "_data"))
    monkeypatch.setenv("GOBLIN_BACKUP_DIR", str(tmp_path / "_backups"))
    monkeypatch.setenv("GOBLIN_CACHE_DIR", str(tmp_path / "_cache"))
