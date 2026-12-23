from .base import Animatronic
from adafruit_servokit import ServoKit
from audio import envelope
from settings import load_settings
import contextlib
import threading
import time

# (key, default, what it does): the defaults the class uses and the settings editor shows
CONFIG_FIELDS = [
    ("arm_pin", 0, "Servo channel (0-15) of the arm"),
    ("mouth_pin", 1, "Servo channel (0-15) of the mouth"),
    ("mouth_movement_delay", 0.6, "Seconds between mouth open/close moves"),
    ("mouth_sync_offset", 0.0, "Seconds the lip-synced mouth lags the sound; negative moves it earlier"),
    ("mouth_min_pulse", 750, "Pulse width in microseconds that puts the mouth servo at 0 degrees"),
    ("mouth_max_pulse", 2250, "Pulse width in microseconds that puts the mouth servo at its far end (180 degrees)"),
    ("mouth_closed_angle", 70, "Mouth servo angle when closed, in degrees"),
    ("mouth_open_angle", 180, "Mouth servo angle when open, in degrees"),
    ("arm_min_pulse", 750, "Pulse width in microseconds that puts the arm servo at 0 degrees"),
    ("arm_max_pulse", 2250, "Pulse width in microseconds that puts the arm servo at its far end (180 degrees)"),
    ("arm_start", 0, "Arm servo start angle, in degrees"),
    ("arm_end", 10, "Arm servo end angle, in degrees"),
    ("arm_duration", 0.5, "Seconds for one arm sweep"),
    ("arm_steps", 200, "Servo steps in one arm sweep (smoothness)"),
    ("arm_delay", 1, "Seconds to wait between arm sweeps"),
    ("arm_test_duration", 3, "Seconds the arm test runs"),
    ("mouth_test_duration", 3, "Seconds the mouth test runs"),
]

CHANNEL_KEYS = ("arm_pin", "mouth_pin")       # servo board channels; the config check makes sure they differ

# what each setting may be, checked when the body loads: (low, high) or (low, high, True) for whole numbers
LIMITS = {
    "arm_pin": (0, 15, True), "mouth_pin": (0, 15, True),
    "mouth_movement_delay": (0.001, 60), "mouth_sync_offset": (-5, 5),
    "mouth_min_pulse": (400, 2600), "mouth_max_pulse": (400, 2600),
    "arm_min_pulse": (400, 2600), "arm_max_pulse": (400, 2600),
    "mouth_closed_angle": (0, 180), "mouth_open_angle": (0, 180),
    "arm_start": (0, 180), "arm_end": (0, 180),
    "arm_duration": (0.001, 60), "arm_steps": (1, 10000, True), "arm_delay": (0, 60),
    "arm_test_duration": (0, 600), "mouth_test_duration": (0, 600),
}


class GSBody(Animatronic):
    # the lanes the web timeline draws for this body, and the actions in each; others share a lane named for the body
    LANES = {"Mouth": ["lip_sync"], "Arm": ["move_arm", "reset_arm"]}

    @classmethod
    def estimate(cls, action, settings):
        """(shortest, longest) seconds an action takes, for the timeline; None when it depends on the sound."""
        if action == "reset_arm":
            return (0.0, float(settings["arm_duration"]))      # already home, or a full sweep back
        return None

    def __init__(self, config_prefix=None):
        prefix = config_prefix or 'animatronic.gs_body'
        # every setting becomes an attribute of the same name: arm_pin, mouth_closed_angle, arm_steps, ...
        vars(self).update(load_settings(prefix, CONFIG_FIELDS, LIMITS))
        for servo in ("arm", "mouth"):
            if getattr(self, f"{servo}_min_pulse") >= getattr(self, f"{servo}_max_pulse"):
                raise ValueError(f"Config setting {prefix}.{servo}_min_pulse must be less than {servo}_max_pulse")

        # --- Log Loaded Values ---
        print("Values Loaded:")
        print(f"Arm Pin: {self.arm_pin}")
        print(f"Mouth Pin: {self.mouth_pin}")
        print(f"Mouth Delay: {self.mouth_movement_delay}s (lip-sync offset {self.mouth_sync_offset}s)")
        print(f"Mouth Angles: {self.mouth_closed_angle}° (Closed) -> {self.mouth_open_angle}° (Open)")
        print(f"Pulse Ranges: arm {self.arm_min_pulse}-{self.arm_max_pulse} µs, mouth {self.mouth_min_pulse}-{self.mouth_max_pulse} µs")
        print(f"Arm Angles: {self.arm_start}° (Start) -> {self.arm_end}° (End)")
        print(f"Arm Motion: {self.arm_duration}s duration, {self.arm_steps} steps, {self.arm_delay}s delay")
        print(f"Test Durations: Arm {self.arm_test_duration}s, Mouth {self.mouth_test_duration}s\n")
        
        kit = ServoKit(channels=16)
        self.arm = kit.servo[self.arm_pin]
        self.mouth = kit.servo[self.mouth_pin]
        # the library assumes 750-2250 us for 0-180 degrees; a servo that wants another range hits its stops
        self.arm.set_pulse_width_range(self.arm_min_pulse, self.arm_max_pulse)
        self.mouth.set_pulse_width_range(self.mouth_min_pulse, self.mouth_max_pulse)

    def config_fields(self):
        return CONFIG_FIELDS

    def config_limits(self):
        return LIMITS

    def animate(self, audio_data: float = None, duration: float = None):
        """
        Move the mouth and arm for as long as the audio lasts. audio_data is the result of a sound step,
        or a number of seconds. `duration` is the old name for the same thing and still works.
        The same as lip_sync and move_arm together; the arm ends at its start angle.
        """
        audio_data = self._audio_of(audio_data, duration)
        duration = self.seconds_of(audio_data)
        mouth = getattr(audio_data, 'mouth', None)      # the sound step's lip-sync track, if it has one
        mode = "lip-syncing" if mouth else "flapping the mouth"
        print(f"Animating GS body for {duration:.1f} seconds, {mode}...")

        talk_thread = threading.Thread(
            target=self._lip_sync if mouth else self._animate_mouth,
            args=(duration, mouth) if mouth else (duration,),
            daemon=True
        )

        arm_thread = threading.Thread(
            target=self._animate_arm,
            args=(duration,),
            daemon=True
        )
        
        talk_thread.start()
        arm_thread.start()
            
        talk_thread.join()
        arm_thread.join()
        
        print("Animation complete!")

    def lip_sync(self, audio_data: float = None, duration: float = None, during: list = None):
        """
        Move only the mouth for as long as the audio lasts, with the words when the audio has a mouth track
        and flapping when it has none. audio_data is the result of a sound step, or a number of seconds.
        during: only while these sound banks play (a bank name or a list of them); the mouth rests between them.
        The mouth ends closed.
        """
        audio_data = self._audio_of(audio_data, duration)
        seconds = self.seconds_of(audio_data)
        mouth = getattr(audio_data, 'mouth', None)
        windows = self._windows(audio_data, during)
        if windows is None:
            print(f"Mouth {'lip-syncing' if mouth else 'flapping'} for {seconds:.1f} seconds...")
            if mouth:
                self._lip_sync(seconds, mouth)
            else:
                self._animate_mouth(seconds)
            return
        print(f"Mouth {'lip-syncing' if mouth else 'flapping'} during {self._banks_text(during)}...")
        if mouth:
            masked = envelope.MouthTrack(mouth)            # silent outside the windows
            step = getattr(mouth, 'step', 0.05)
            for index in range(len(masked)):
                at = index * step
                if not any(start <= at < end for start, end in windows):
                    masked[index] = 0.0
            masked.step = step
            self._lip_sync(seconds, masked)
        else:
            self._run_windows(windows, lambda length: self._animate_mouth(length))

    def move_arm(self, audio_data: float = None, duration: float = None, during: list = None):
        """
        Move only the arm, sweeping back and forth for as long as the audio lasts. audio_data is the result of
        a sound step, or a number of seconds. during: only while these sound banks play (a bank name or a list
        of them). The arm stays wherever the sweep stopped: use reset_arm to bring it back to its start angle.
        """
        audio_data = self._audio_of(audio_data, duration)
        seconds = self.seconds_of(audio_data)
        windows = self._windows(audio_data, during)
        if windows is None:
            print(f"Arm moving for {seconds:.1f} seconds...")
            self._animate_arm(seconds, False)
            return
        print(f"Arm moving during {self._banks_text(during)}...")
        self._run_windows(windows, lambda length: (self._arm_home(), self._animate_arm(length, False)))

    def reset_arm(self):
        """Move the arm back to its start angle, smoothly, from wherever it is."""
        print(f"Arm returning to its start angle ({self.arm_start}°).")
        self._arm_home()

    @staticmethod
    def _banks_text(during):
        return ", ".join([during] if isinstance(during, str) else [str(bank) for bank in during])

    @staticmethod
    def _windows(audio_data, during):
        """[(start, end)] of the named banks within the audio, merged where they touch; None if during is not given."""
        if during is None or during == []:
            return None
        banks = [during] if isinstance(during, str) else list(during)
        spans = getattr(audio_data, 'spans', None)
        if spans is None:
            raise ValueError("'during' needs the result of a sound step as audio_data, so it can tell where each bank plays")
        windows = []
        for bank, start, end in spans:
            if bank in banks:
                if windows and abs(windows[-1][1] - start) < 1e-6:
                    windows[-1] = (windows[-1][0], end)
                else:
                    windows.append((start, end))
        if not windows:
            raise ValueError(f"the sound step did not play {GSBody._banks_text(banks)}")
        return windows

    @staticmethod
    def _run_windows(windows, run):
        """Call run(length) for each window, at the window's start (measured from now)."""
        began = time.monotonic()
        for start, end in windows:
            time.sleep(max(0.0, began + start - time.monotonic()))
            run(max(0.0, end - start))

    @staticmethod
    def _audio_of(audio_data, duration):
        if audio_data is None:
            audio_data = duration
        if audio_data is None:
            raise ValueError("this needs audio_data: the audio result, or a number of seconds")
        return audio_data

    def _arm_home(self):
        """Smoothly to arm_start. A part-way move takes a matching part of a sweep's time."""
        try:
            current = self.arm.angle
        except Exception:
            current = None
        if current is None or abs(current - self.arm_start) < self.ANGLE_RESOLUTION:
            self.arm.angle = self.arm_start              # nothing to travel, or the servo is not holding a position
            return
        reach = abs(self.arm_end - self.arm_start)
        share = 1.0 if reach == 0 else min(1.0, abs(current - self.arm_start) / reach)
        steps = max(2, round(self.arm_steps * share))
        self._smooth_servo_movement(self.arm, current, self.arm_start, self.arm_duration * share, steps)

    # ----- test screen -----

    def test_actions(self, audio=None):
        """What the test screen offers. Lip-sync entries need the audio player."""
        from test_actions import Action, AdjustAction, LipSyncAction
        actions = [
            Action("Arm Sweep", self._arm_sweep),
            Action("Arm Start", self._arm_to_start),
            Action("Arm End", self._arm_to_end),
            Action("Arm Reset", self.reset_arm),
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
            lines = check({"arm": self.arm_pin, "mouth": self.mouth_pin},
                          {"arm": (self.arm_min_pulse, self.arm_max_pulse),
                           "mouth": (self.mouth_min_pulse, self.mouth_max_pulse)})
        except Exception as error:
            print(f"Could not read the I2C bus: {type(error).__name__}: {error}")
            return
        for line in lines:
            print(line)

    def _arm_sweep(self):
        print(f"Arm: {self.arm_start}° to {self.arm_end}° and back, {self.arm_duration} s each way.")
        self._smooth_servo_movement(self.arm, self.arm_start, self.arm_end, self.arm_duration, self.arm_steps)
        self._smooth_servo_movement(self.arm, self.arm_end, self.arm_start, self.arm_duration, self.arm_steps)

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
        self._animate_arm(self.arm_test_duration)
        self._animate_mouth(self.mouth_test_duration)

    def _animate_mouth(self, duration):
        print("Starting mouth animation...")
        deadline = time.monotonic() + duration
        try:
            while time.monotonic() < deadline:
                self.mouth.angle = self.mouth_open_angle
                self._pause(self.mouth_movement_delay, deadline)
                self.mouth.angle = self.mouth_closed_angle
                self._pause(self.mouth_movement_delay, deadline)
        finally:
            self._close_mouth()

    def _lip_sync(self, duration, levels):
        """Open the mouth as far as the track says, every levels.step seconds, kept to the clock."""
        print("Starting lip-sync...")
        step = getattr(levels, 'step', 0.05)
        began = time.monotonic()
        angle = None
        try:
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
        finally:
            if angle != self.mouth_closed_angle:
                self._close_mouth()

    def _animate_arm(self, duration, rest=True):
        """Sweep the arm back and forth for `duration` seconds and no longer, then (if rest) put it at its start."""
        print("Starting arm animation...")
        deadline = time.monotonic() + duration
        try:
            while time.monotonic() < deadline:
                for start, end in ((self.arm_start, self.arm_end), (self.arm_end, self.arm_start)):
                    self._smooth_servo_movement(self.arm, start, end, self.arm_duration, self.arm_steps, deadline)
                    self._pause(self.arm_delay, deadline)
        finally:
            if rest:
                with contextlib.suppress(Exception):    # the servo may be what failed
                    self.arm.angle = self.arm_start

    @staticmethod
    def _pause(seconds, deadline):
        """Sleep, but not past the deadline."""
        time.sleep(max(0.0, min(seconds, deadline - time.monotonic())))

    def _close_mouth(self):
        """Close the mouth; True if the servo took the command. Runs from cleanup paths, so a failure is
        reported but never raised over whatever error brought us here."""
        try:
            self.mouth.angle = self.mouth_closed_angle
            return True
        except Exception as error:
            print(f"Could not close the mouth: {type(error).__name__}: {error}")
            return False

    # A servo cannot tell apart angles closer than about half a degree (the board's pulse steps are that coarse),
    # so a move only sends the angles that differ by that much, and always the last one.
    ANGLE_RESOLUTION = 0.5

    def _smooth_servo_movement(self, servo, start_angle, end_angle, duration, steps=50, deadline=None):
        angle_increment = (end_angle - start_angle) / steps
        time_per_step = duration / steps
        sent = None
        for i in range(steps + 1):
            if deadline is not None and time.monotonic() >= deadline:
                return
            angle = start_angle + (angle_increment * i)
            if sent is None or i == steps or abs(angle - sent) >= self.ANGLE_RESOLUTION:
                servo.angle = sent = angle
            time.sleep(time_per_step)

    def shutdown(self):
        """Close the mouth and let both servos go. The servo board keeps sending the last position after the
        program ends, so without this the servos hold their place (and strain against anything in the way)."""
        if self._close_mouth():
            time.sleep(0.3)         # let the mouth get there
        for servo in (self.mouth, self.arm):
            with contextlib.suppress(Exception):
                servo.angle = None
