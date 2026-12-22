from .base import Activator
from gpiozero import Button
from settings import load_settings

# (key, default, what it does)
CONFIG_FIELDS = [
    ("trigger_pin", 21, "BCM GPIO number to listen on; the input is pulled up, so the sensor connects it to ground"),
    ("bounce_time", 0.05, "Seconds after a trigger in which further changes are ignored (0 to turn off)"),
]
GPIO_PIN_KEYS = ("trigger_pin",)
LIMITS = {"trigger_pin": (0, 27, True), "bounce_time": (0, 5)}


class GpioZeroButton(Activator):
    """
    A GPIO button/sensor activator backed by gpiozero's Button class.
    Compatible with any component that signals via a digital GPIO pin:
    physical buttons, IR beam sensors, reed switches, etc.
    """
    def __init__(self, config_prefix=None):
        prefix = config_prefix or 'activator.gpiozero_button'
        conf = load_settings(prefix, CONFIG_FIELDS, LIMITS)
        print("Values Loaded:")
        self.trigger_pin = conf['trigger_pin']
        self.bounce_time = conf['bounce_time']
        print(f"Trigger Pin: {self.trigger_pin}")
        self.sensor = Button(self.trigger_pin, pull_up=True, bounce_time=self.bounce_time or None)

    def start(self, callback):
        print(f"Initializing GpioZeroButton activator on pin {self.trigger_pin}...")
        # Depending on wiring, may need `when_released = callback` if it triggers when the signal is restored.
        self.sensor.when_pressed = callback
        print("GpioZeroButton Activator is ready. Waiting for trigger...")

    def shutdown(self):
        sensor = getattr(self, 'sensor', None)
        if sensor is None:
            return
        sensor.close()
        del self.sensor
        print("GpioZeroButton Activator is shut down.")
