from .base import Animatronic
from adafruit_servokit import ServoKit
from src.config import Config
import threading
import time

# (key, default, what it does): the defaults the class uses and the settings editor shows
CONFIG_FIELDS = [
    ("arm_pin", 0, "Servo channel (0-15) of the arm"),
    ("mouth_pin", 1, "Servo channel (0-15) of the mouth"),
    ("mouth_movement_delay", 0.6, "Seconds between mouth open/close moves"),
    ("mouth_sync_offset", 0.0, "Seconds the lip-synced mouth lags the sound; negative moves it earlier"),
    ("mouth_closed_angle", 70, "Mouth servo angle when closed, in degrees"),
    ("mouth_open_angle", 180, "Mouth servo angle when open, in degrees"),
    ("arm_start", 0, "Arm servo start angle, in degrees"),
    ("arm_end", 10, "Arm servo end angle, in degrees"),
    ("arm_duration", 0.5, "Seconds for one arm sweep"),
    ("arm_steps", 200, "Servo steps in one arm sweep (smoothness)"),
    ("arm_delay", 1, "Seconds to wait between arm sweeps"),
    ("arm_test_duration", 3, "Seconds the arm test runs"),
    ("mouth_test_duration", 3, "Seconds the mouth test runs"),
]
_DEFAULTS = {key: default for key, default, _ in CONFIG_FIELDS}


class GSBody(Animatronic):
    def __init__(self, config_prefix=None):
        config = Config()
        prefix = config_prefix or 'animatronic.gs_body'

        def get_conf(key):
            return config.get(f'{prefix}.{key}', _DEFAULTS[key])
        
        # Load servo pin configuration with defaults
        self.arm_pin   = get_conf('arm_pin')
        self.mouth_pin = get_conf('mouth_pin')
        
        # Load mouth animation parameters with defaults
        self.mouth_movement_delay = get_conf('mouth_movement_delay')
        self.mouth_sync_offset    = get_conf('mouth_sync_offset')
        self.mouth_closed_angle   = get_conf('mouth_closed_angle')
        self.mouth_open_angle     = get_conf('mouth_open_angle')
        
        # Load arm animation parameters with defaults
        self.arm_start    = get_conf('arm_start')
        self.arm_end      = get_conf('arm_end')
        self.arm_duration = get_conf('arm_duration')
        self.arm_steps    = get_conf('arm_steps')
        self.arm_delay    = get_conf('arm_delay')
        
        # Load test parameters with defaults
        self.arm_test_duration   = get_conf('arm_test_duration')
        self.mouth_test_duration = get_conf('mouth_test_duration')

        # --- Log Loaded Values ---
        print("Values Loaded:")
        print(f"Arm Pin: {self.arm_pin}")
        print(f"Mouth Pin: {self.mouth_pin}")
        print(f"Mouth Delay: {self.mouth_movement_delay}s (lip-sync offset {self.mouth_sync_offset}s)")
        print(f"Mouth Angles: {self.mouth_closed_angle}° (Closed) -> {self.mouth_open_angle}° (Open)")
        print(f"Arm Angles: {self.arm_start}° (Start) -> {self.arm_end}° (End)")
        print(f"Arm Motion: {self.arm_duration}s duration, {self.arm_steps} steps, {self.arm_delay}s delay")
        print(f"Test Durations: Arm {self.arm_test_duration}s, Mouth {self.mouth_test_duration}s\n")
        
        kit = ServoKit(channels=16)
        self.arm = kit.servo[self.arm_pin]
        self.mouth = kit.servo[self.mouth_pin]

    def config_fields(self):
        return CONFIG_FIELDS

    def animate(self, audio_data=None, duration=None):
        """
        Moves the body for as long as the audio lasts. audio_data is the result of audio.play_sequence,
        or a number of seconds. `duration` is the old name for the same thing and still works.
        """
        if audio_data is None:
            audio_data = duration
        if audio_data is None:
            raise ValueError("animate needs audio_data: the audio result, or a number of seconds")
        duration = self.seconds_of(audio_data)
        mouth = getattr(audio_data, 'mouth', None)      # audio.play_sequence's lip-sync track, if it has one
        mode = "lip-syncing" if mouth else "flapping the mouth"
        print(f"Animating GS body for {duration:.1f} seconds, {mode}...")

        talk_thread = threading.Thread(
            target=self.__lip_sync if mouth else self.__animate_mouth,
            args=(duration, mouth) if mouth else (duration,),
            daemon=True
        )

        arm_thread = threading.Thread(
            target=self.__animate_arm,
            args=(duration,),
            daemon=True
        )
        
        talk_thread.start()
        arm_thread.start()
            
        talk_thread.join()
        arm_thread.join()
        
        print("Animation complete!")

    # ----- test screen -----

    def test_actions(self, components=None):
        """What the test screen offers. Lip-sync entries need the audio player, so they come from `components`."""
        from test_actions import Action, AdjustAction, LipSyncAction
        actions = [
            Action("Arm Sweep", self._arm_sweep),
            Action("Arm Start", self._arm_to_start),
            Action("Arm End", self._arm_to_end),
            Action("Mouth Open", self._mouth_open),
            Action("Mouth Close", self._mouth_close),
            Action("Mouth Flap", self._flap_until, stoppable=True),
            Action("Arm and Mouth Test", self.test),
            Action("I2C Check", self._i2c_check),
            AdjustAction("Set Mouth Angles", self.mouth, "Mouth servo", self.mouth_closed_angle,
                         [("c", "closed", "mouth_closed_angle", self.mouth_closed_angle),
                          ("o", "open", "mouth_open_angle", self.mouth_open_angle)],
                         channel=self.mouth_pin, channel_key="mouth_pin"),
            AdjustAction("Set Arm Angles", self.arm, "Arm servo", self.arm_start,
                         [("s", "start", "arm_start", self.arm_start),
                          ("e", "end", "arm_end", self.arm_end)],
                         channel=self.arm_pin, channel_key="arm_pin"),
        ]
        audio = (components or {}).get('audio')
        if getattr(audio, 'bank_names', []):
            actions.append(LipSyncAction("Lip-Sync", audio, lambda bank, file: self._lip_sync_sound(audio, bank, file)))
        return actions

    def status(self):
        def angle_of(servo):
            try:
                value = servo.angle
            except Exception:
                value = None
            return "?" if value is None else f"{value:.0f}°"
        return (f"arm (channel {self.arm_pin}) at {angle_of(self.arm)}   "
                f"mouth (channel {self.mouth_pin}) at {angle_of(self.mouth)}   "
                f"closed {self.mouth_closed_angle}° open {self.mouth_open_angle}°")

    def _i2c_check(self):
        """What i2cdetect shows, plus the servo board's state and the pulse it is sending to each servo."""
        from animatronic.i2c_check import check
        try:
            lines = check({"arm": self.arm_pin, "mouth": self.mouth_pin})
        except Exception as error:
            print(f"Could not read the I2C bus: {type(error).__name__}: {error}")
            return
        for line in lines:
            print(line)

    def _arm_sweep(self):
        print(f"Arm: {self.arm_start}° to {self.arm_end}° and back, {self.arm_duration} s each way.")
        self.__smooth_servo_movement(self.arm, self.arm_start, self.arm_end, self.arm_duration, self.arm_steps)
        self.__smooth_servo_movement(self.arm, self.arm_end, self.arm_start, self.arm_duration, self.arm_steps)

    def _arm_to_start(self):
        print(f"Arm at its start angle ({self.arm_start}°).")
        self.arm.angle = self.arm_start

    def _arm_to_end(self):
        print(f"Arm at its end angle ({self.arm_end}°).")
        self.arm.angle = self.arm_end

    def _flap_until(self, stop):
        print("Mouth flapping; stop it when ready.")
        try:
            while not stop.is_set():
                self.mouth.angle = self.mouth_open_angle
                if stop.wait(self.mouth_movement_delay):
                    break
                self.mouth.angle = self.mouth_closed_angle
                stop.wait(self.mouth_movement_delay)
        finally:
            self.mouth.angle = self.mouth_closed_angle

    def _mouth_open(self):
        print(f"Mouth open ({self.mouth_open_angle}°).")
        self.mouth.angle = self.mouth_open_angle

    def _mouth_close(self):
        print(f"Mouth closed ({self.mouth_closed_angle}°).")
        self.mouth.angle = self.mouth_closed_angle

    def _lip_sync_sound(self, audio, bank, file_name=None):
        """Play a sound of the bank (the next one, if no file is named) and move the mouth with it, as a sequence would."""
        audio_data = audio.play(bank, file_name)
        if not float(audio_data):
            print(f"Nothing to play in '{bank}'.")
            return
        if audio_data.mouth is None:
            print("This sound has no mouth track (is audio_player.mouth_tracks off?); the mouth will flap.")
        self.animate(audio_data)

    def test(self):
        """
        Runs a quick diagnostic sweep of animatronic.
        """
        print(f"Testing arm (for {self.arm_test_duration}s) and mouth (for {self.mouth_test_duration}s) servos...")
        self.__animate_arm(self.arm_test_duration)
        self.__animate_mouth(self.mouth_test_duration)

    def __animate_mouth(self, duration):
        print("Starting mouth animation...")
        start_time = time.time()
        
        while (time.time() - start_time) < duration:
            self.mouth.angle = self.mouth_open_angle
            time.sleep(self.mouth_movement_delay)
            self.mouth.angle = self.mouth_closed_angle
            time.sleep(self.mouth_movement_delay)

    def __lip_sync(self, duration, levels):
        """Open the mouth as far as the track says, every levels.step seconds, kept to the clock."""
        print("Starting lip-sync...")
        step = getattr(levels, 'step', 0.05)
        began = time.monotonic()
        angle = None
        for index, level in enumerate(levels):
            due = began + index * step + self.mouth_sync_offset
            if due < time.monotonic() - step:      # running late (or an early offset): skip, don't fall behind
                continue
            time.sleep(max(0.0, due - time.monotonic()))
            if time.monotonic() - began >= duration:
                break
            target = round(self.mouth_closed_angle + level * (self.mouth_open_angle - self.mouth_closed_angle), 1)
            if target != angle:         # no need to tell the servo what it already has
                self.mouth.angle = angle = target
        if angle != self.mouth_closed_angle:
            self.mouth.angle = self.mouth_closed_angle

    def __animate_arm(self, duration):
        print("Starting arm animation...")
        start_time = time.time()
        
        while (time.time() - start_time) < duration:
            self.__smooth_servo_movement(self.arm, self.arm_start, self.arm_end, self.arm_duration, self.arm_steps)
            time.sleep(self.arm_delay)
            self.__smooth_servo_movement(self.arm, self.arm_end, self.arm_start, self.arm_duration, self.arm_steps)
            time.sleep(self.arm_delay)

    def __smooth_servo_movement(self, servo, start_angle, end_angle, duration, steps=50):
        angle_increment = (end_angle - start_angle) / steps
        time_per_step = duration / steps
        
        for i in range(steps + 1):
            servo.angle = start_angle + (angle_increment * i)
            time.sleep(time_per_step)