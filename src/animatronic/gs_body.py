from .base import Animatronic
from adafruit_servokit import ServoKit
from src.config import Config
import threading
import time

# (key, default, what it does): the defaults the class uses and the settings editor shows
CONFIG_FIELDS = [
    ("arm_pin", 0, "Servo channel (0-15) of the arm"),
    ("mouth_pin", 1, "Servo channel (0-15) of the mouth"),
    ("mouth_movement_delay", 0.2, "Seconds between mouth open/close moves"),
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