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
