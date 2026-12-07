"""Two-motor, front-to-back single-card dealer with an IR beam sensor.

Running on one built dispenser. The steps-per-mm figures, the card length offset and
the other motion defaults are calculated starting values: calibrate them.

Pin numbers are BCM numbers (gpiozero).
"""
import os
import select
import sys
import termios
import threading
import time
import tty
from contextlib import contextmanager

from gpiozero import DigitalInputDevice, DigitalOutputDevice

from src.config import Config
from dispenser.base import Dispenser
from test_actions import Action


# Calculated, not measured: 2038 full steps per motor revolution
PICK_STEPS_PER_MM = 27.03   # 2038 / (pi * 24 mm roller)
EXIT_STEPS_PER_MM = 16.22   # 2038 / 2 / (pi * 20 mm roller), 2:1 gears

# Limits for the diagnostic moves in test()
TEST_RATE = 100             # full steps per second
TEST_DEFAULT_MM = 10.0
TEST_MAX_MM = 40.0
BEAM_WATCH_SECONDS = 20

FORWARD_MEANING = ("Forward means the top surface of the roller moves toward the front "
                   "(the direction a card travels).")

# (key, default, what it does): the defaults the class uses and the settings editor shows
CONFIG_FIELDS = [
    ("dispense_delay", 1.0, "Seconds to wait between cards when dealing several"),
    ("pick_pins", [17, 18, 27, 22], "BCM pins to IN1..IN4 of the pick motor's driver board"),
    ("exit_pins", [5, 6, 12, 13], "BCM pins to IN1..IN4 of the exit motor's driver board"),
    ("beam_pin", 16, "BCM pin of the phototransistor collector"),
    ("pick_direction", -1, "1 or -1; flip it if the pick roller runs backwards"),
    ("exit_direction", 1, "1 or -1; flip it if the exit rollers run backwards"),
    ("step_rate", 400, "Top speed in full steps per second"),
    ("acceleration", 1500, "Full steps per second squared"),
    ("card_length_mm", 88.9, "Length of one card"),
    ("length_tolerance_mm", 4.0, "How far a measured length may differ before double feed / short read"),
    ("length_offset_mm", 4.6, "Subtracted from the measured length; raise it if single cards read long"),
    ("pick_limit_mm", 40, "Pick travel before giving up with 'no card'"),
    ("pick_after_mm", 12, "Extra pick travel after the beam blocks, then the pick motor stops"),
    ("clear_limit_mm", 140, "Exit travel with the beam blocked before reporting a jam"),
    ("beam_clear_grace_mm", 3, "Exit travel the beam must stay clear to count as the card's end; shorter clears are flicker"),
    ("eject_mm", 20, "Exit travel after the card clears; 20 drops it, 3 holds it in the rollers"),
    ("debug", False, "Print a timeline of motor and beam events after each card"),
]
_DEFAULTS = {key: default for key, default, _ in CONFIG_FIELDS}


@contextmanager
def _single_keys():
    """Read key presses without waiting. Yields a function that returns b'' when none is pending."""
    fd = sys.stdin.fileno()
    saved = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd)       # keys arrive one at a time; Ctrl-C still works
        def read():
            if not select.select([fd], [], [], 0)[0]:
                return b''
            data = os.read(fd, 32)
            if not data:
                raise EOFError("input closed")  # select reports a closed input as readable
            return data
        yield read
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)


class _Motor:
    """One 28BYJ-48 on a ULN2003 board, stepped without blocking."""

    # Full-step order for IN1..IN4, the same as the framework's motor.Stepper
    SEQUENCE = ((1, 1, 0, 0), (0, 1, 1, 0), (0, 0, 1, 1), (1, 0, 0, 1))

    def __init__(self, pins, direction, steps_per_mm, max_rate, accel):
        self.pins = [DigitalOutputDevice(p) for p in pins]
        self.direction = 1 if direction >= 0 else -1
        self.steps_per_mm = steps_per_mm
        self.max_rate = max_rate
        self.accel = accel
        self.index = 0
        self.steps = 0
        self.rate = 0.0
        self.due = 0.0
        self.running = False
        self.sign = 1
        self.limit = max_rate

    def start(self, sign=1, rate=None):
        """Start from rest. sign -1 runs backwards; rate overrides the top speed."""
        self.sign = sign
        self.limit = rate or self.max_rate
        self.rate = 0.0
        self.due = time.monotonic()
        self.running = True

    def stop(self):
        self.running = False

    def run(self, now):
        """Take one step if it is due."""
        if not self.running or now < self.due:
            return
        self.index = (self.index + self.direction * self.sign) % len(self.SEQUENCE)
        for pin, level in zip(self.pins, self.SEQUENCE[self.index]):
            pin.value = level
        self.steps += 1
        # ramp up from rest; timing from `now` means a late step is never followed by a burst
        self.rate = min(self.limit, (self.rate ** 2 + 2 * self.accel) ** 0.5)
        self.due = now + 1.0 / self.rate

    def mm_since(self, mark):
        return (self.steps - mark) / self.steps_per_mm

    def off(self):
        """Stop and release the coils so the motor stays cool."""
        self.running = False
        for pin in self.pins:
            pin.off()

    def close(self):
        self.off()
        for pin in self.pins:
            pin.close()


class TwoMotorCardDispenser(Dispenser):
    """Pick roller plus geared exit rollers, with a beam that sees each card."""

    def __init__(self, config_prefix=None):
        if config_prefix is None:
            super().__init__()
            prefix = 'dispenser.two_motor_card'
        else:
            super().__init__(config_prefix)
            prefix = config_prefix

        config = Config()

        def conf(key):
            return config.get(f'{prefix}.{key}', _DEFAULTS[key])

        # BCM GPIO numbers
        pick_pins = conf('pick_pins')
        exit_pins = conf('exit_pins')
        beam_pin = conf('beam_pin')

        for key, pins in (('pick_pins', pick_pins), ('exit_pins', exit_pins)):
            if not isinstance(pins, (list, tuple)) or len(pins) != 4:
                raise ValueError(f"{prefix}.{key} must be a list of four BCM pin numbers, got {pins!r}")

        rate = conf('step_rate')           # full steps per second
        accel = conf('acceleration')      # full steps per second squared
        self.pick = _Motor(pick_pins, conf('pick_direction'),
                           PICK_STEPS_PER_MM, rate, accel)
        self.exit = _Motor(exit_pins, conf('exit_direction'),
                           EXIT_STEPS_PER_MM, rate, accel)

        # phototransistor to ground: low while it sees light, high while a card blocks it
        self.beam = DigitalInputDevice(beam_pin, pull_up=True)

        self.card_length = conf('card_length_mm')
        self.tolerance = conf('length_tolerance_mm')
        self.length_offset = conf('length_offset_mm')   # calibrate with single cards
        self.pick_limit = conf('pick_limit_mm')          # no card after this much pick travel
        self.pick_after = conf('pick_after_mm')          # pick on until the exit rollers have it
        self.clear_limit = conf('clear_limit_mm')
        self.clear_grace = conf('beam_clear_grace_mm')   # a clear shorter than this is a flicker
        self.eject = conf('eject_mm')   # 20 drops the card out; 3 holds it in the exit rollers
        self.debug = conf('debug')   # print a timeline after each card
        self.last_result = None
        self._timeline = None
        # a coin trigger and the test menu share the motors; only one may use them at a time
        self._in_use = threading.RLock()

        print(f"Debug Timeline: {'on' if self.debug else 'off'}")
        print(f"Pick Pins: {pick_pins}")
        print(f"Exit Pins: {exit_pins}")
        print(f"Beam Pin: {beam_pin} ({'blocked' if self._blocked() else 'clear'})")
        print("")

    def _blocked(self):
        return not self.beam.is_active

    # ----- debug timeline -----
    # Events are stored while the motors run and printed afterwards,
    # so that printing does not disturb the step timing.

    def _start_timeline(self):
        self._timeline = [] if self.debug else None
        self._origin = (time.monotonic(), self.pick.steps, self.exit.steps)
        self._beam_was = None

    def _log(self, event):
        if self._timeline is None:
            return
        start, pick_mark, exit_mark = self._origin
        self._timeline.append((time.monotonic() - start, self.pick.mm_since(pick_mark),
                               self.exit.mm_since(exit_mark), event))

    def _beam(self):
        """Read the beam, logging each change."""
        blocked = self._blocked()
        if blocked != self._beam_was:
            self._beam_was = blocked
            self._log(f"beam {'BLOCKED' if blocked else 'CLEAR'}")
        return blocked

    def _stop(self, name, motor, why):
        if motor.running:
            motor.stop()
            self._log(f"{name} motor stop ({why})")

    def _print_timeline(self):
        if self._timeline is None:
            return
        print("  time s  pick mm  exit mm  event")
        for seconds, pick_mm, exit_mm, event in self._timeline:
            print(f"  {seconds:6.3f}  {pick_mm:7.1f}  {exit_mm:7.1f}  {event}")
        self._timeline = None

    def _spin(self):
        now = time.monotonic()
        self.pick.run(now)
        self.exit.run(now)
        due = [m.due for m in (self.pick, self.exit) if m.running]
        if due:
            time.sleep(max(0.0, min(due) - time.monotonic()))

    def _report(self, result, detail=""):
        self.last_result = result
        self._log(f"result: {result}{detail}")
        print(f"Card dispenser: {result}{detail}")

    def _dispense_one(self):
        if not self._in_use.acquire(blocking=False):
            print("Card dispenser: busy, ignoring this request")
            return
        try:
            self._deal_card()
        finally:
            self._in_use.release()

    def _deal_card(self):
        self._start_timeline()
        pick, exit_ = self.pick, self.exit
        try:
            if self._beam():
                self._report("jam, beam already blocked")
                return

            mark = exit_.steps
            exit_.start()
            self._log("exit motor start")
            while exit_.mm_since(mark) < 2:                 # exit rollers first
                self._spin()

            mark = pick.steps
            pick.start()
            self._log("pick motor start")
            while not self._beam():
                self._spin()
                if pick.mm_since(mark) > self.pick_limit:
                    self._report("no card")
                    return

            pick_mark, exit_mark = pick.steps, exit_.steps
            cleared_at = None       # exit position where the beam went clear, until it stays clear
            while True:
                if self._beam():
                    if cleared_at is not None:
                        self._log(f"beam blocked again within {self.clear_grace} mm: the card continues")
                        cleared_at = None
                elif cleared_at is None:
                    cleared_at = exit_.steps
                elif exit_.mm_since(cleared_at) >= self.clear_grace:
                    break           # clear for the whole grace distance: the card has passed
                self._spin()
                if pick.running and pick.mm_since(pick_mark) >= self.pick_after:
                    self._stop("pick", pick, f"{self.pick_after} mm after the beam blocked")
                if exit_.mm_since(exit_mark) > self.clear_limit:
                    self._report("jam")
                    return
            travel = (cleared_at - exit_mark) / exit_.steps_per_mm     # to where it first cleared
            length = travel - self.length_offset
            self._log(f"card length {travel:.1f} - {self.length_offset} offset = {length:.1f} mm")
            self._stop("pick", pick, "card cleared the beam")

            mark = cleared_at
            self._log(f"eject {self.eject} mm")
            while exit_.mm_since(mark) < self.eject:
                self._spin()
                if self._timeline is not None:
                    self._beam()    # log anything following the card
            self._stop("exit", exit_, "eject done")

            if length > self.card_length + self.tolerance:
                result = "double feed"
            elif length < self.card_length - self.tolerance:
                result = "short read"
            else:
                result = "dealt"
            self._report(result, f" (length {length:.1f} mm)")
        except BaseException as error:
            self._log(f"interrupted by {type(error).__name__}")
            raise
        finally:
            pick.off()
            exit_.off()
            self._log("coils released")
            self._print_timeline()

    # ----- diagnostics -----

    def config_fields(self):
        return CONFIG_FIELDS

    def status(self):
        def motor(m):
            return 'running' if m.running else 'idle'
        return (f"beam {'BLOCKED' if self._blocked() else 'clear'}   pick {motor(self.pick)}   "
                f"exit {motor(self.exit)}   last result: {self.last_result or '-'}")

    def test_actions(self):
        """Entries for the test screen. Distances are fixed; the plain menu asks for them."""
        def guarded(func):
            def run(*args):
                with self._in_use:      # waits for a card that is being dealt
                    try:
                        func(*args)
                    finally:
                        self.pick.off()
                        self.exit.off()
            return run

        mm = TEST_DEFAULT_MM
        return [
            Action("Beam Check (until stopped)", guarded(self._test_beam), stoppable=True),
            Action("Pick Motor: Coil Check", guarded(lambda: self._test_coils('pick', self.pick))),
            Action("Exit Motor: Coil Check", guarded(lambda: self._test_coils('exit', self.exit))),
            Action(f"Pick Motor: Move Test ({mm:g} mm forward, {mm:g} mm back)",
                   guarded(lambda: self._test_motor('pick', self.pick, mm))),
            Action(f"Exit Motor: Move Test ({mm:g} mm forward, {mm:g} mm back)",
                   guarded(lambda: self._test_motor('exit', self.exit, mm))),
            Action("Dispense One Card", guarded(self._test_dispense)),
            Action("Run Both Motors (until stopped, beam not used)", guarded(self._run_until), stoppable=True),
        ]

    def test(self):
        """Interactive step-by-step hardware checks, called from the test menu."""
        actions = {
            '1': ("Beam Check", self._test_beam),
            '2': ("Pick Motor: Coil Check", lambda: self._test_coils('pick', self.pick)),
            '3': ("Exit Motor: Coil Check", lambda: self._test_coils('exit', self.exit)),
            '4': ("Pick Motor: Move Test", lambda: self._test_motor('pick', self.pick)),
            '5': ("Exit Motor: Move Test", lambda: self._test_motor('exit', self.exit)),
            '6': ("Dispense one card and print the result", self._test_dispense),
            '7': ("Run both motors until stopped (beam not used)", self._test_run),
        }
        while True:
            print("\nTwo-motor card dispenser tests (Ctrl-C stops a running test)")
            print(FORWARD_MEANING)
            for key, (description, _) in actions.items():
                print(f"{key}. {description}")
            print("0. Back")

            try:
                choice = input("Enter your choice: ").strip()
            except (KeyboardInterrupt, EOFError):
                print("")
                return
            if choice == '0':
                return
            if choice not in actions:
                print("Invalid input.")
                continue

            with self._in_use:      # waits for a card that is being dealt
                try:
                    actions[choice][1]()
                except (KeyboardInterrupt, EOFError):
                    print("\nStopped.")
                finally:
                    self.pick.off()
                    self.exit.off()

    def _ask_mm(self, maximum):
        raw = input(f"Distance in mm [{TEST_DEFAULT_MM:g}, max {maximum:g}]: ").strip()
        try:
            mm = float(raw) if raw else TEST_DEFAULT_MM
        except ValueError:
            mm = 0
        if not 0 < mm <= maximum:
            print(f"Enter a number above 0 and no more than {maximum:g}.")
            return None
        return mm

    def _jog(self, moves, sign=1):
        """Run (motor, mm, rate) moves together, then release the coils."""
        pending = []
        try:
            for motor, mm, rate in moves:
                pending.append((motor, motor.steps + round(mm * motor.steps_per_mm)))
                motor.start(sign, rate)
            while pending:
                self._spin()
                for motor, target in list(pending):
                    if motor.steps >= target:
                        motor.stop()
                        pending.remove((motor, target))
        finally:
            for motor, _, _ in moves:
                motor.off()

    def _test_beam(self, stop=None):
        """Print each beam change; for BEAM_WATCH_SECONDS, or until stop is set."""
        print("Slide a card into the gap, then take it out. Expect CLEAR -> BLOCKED -> CLEAR.")
        last = None
        start = time.monotonic()
        end = None if stop else start + BEAM_WATCH_SECONDS
        while (end is None or time.monotonic() < end) and not (stop and stop.is_set()):
            state = "BLOCKED" if self._blocked() else "CLEAR"
            if state != last:
                print(f"  {time.monotonic() - start:6.2f} s  {state}")
                last = state
            time.sleep(0.02)
        print("If it never changed, check that the emitter is lit (a phone camera can show it),")
        print("the receiver wiring and beam_pin.")

    def _test_coils(self, name, motor):
        print(f"{name}: energising one coil at a time, 1 s each. The shaft should twitch, not spin.")
        try:
            for number, pin in enumerate(motor.pins, start=1):
                motor.off()
                print(f"  IN{number} only")
                pin.on()
                time.sleep(1.0)
        finally:
            motor.off()

    def _test_motor(self, name, motor, mm=None):
        print(FORWARD_MEANING)
        if motor is self.pick:
            print("The pick roller has a one-way bearing and turns freely by hand in the feed direction,")
            print("so judge direction while the motor drives it. On the way back the motor turns but the")
            print("roller is expected to stay still or only drag.")
        mm = mm or self._ask_mm(TEST_MAX_MM)
        if mm is None:
            return
        for index, sign in enumerate((1, -1)):
            if index:
                time.sleep(1.0)
            print(f"{name}: {mm:g} mm {'FORWARD' if sign > 0 else 'BACK'}")
            self._jog([(motor, mm, TEST_RATE)], sign=sign)
        print(f"If forward was backwards, flip the sign of {name}_direction in the config.")

    def _test_dispense(self):
        debug, self.debug = self.debug, True    # always show the timeline here
        try:
            self.dispense(1)
        finally:
            self.debug = debug
        print(f"Result: {self.last_result}")

    def _test_run(self):
        print(FORWARD_MEANING)
        print("Both motors run forward at normal speed. The beam is ignored, so cards keep")
        print("feeding until you stop.")
        print("Enter = start / stop, Esc = back")
        with _single_keys() as read_key:
            started = None
            while True:
                key = read_key()
                if key == b'\x1b':
                    break
                if key in (b'\n', b'\r'):
                    if started is None:
                        marks = (self.pick.steps, self.exit.steps)
                        started = time.monotonic()
                        self.pick.start()
                        self.exit.start()
                        print("Running. Enter to stop.")
                    else:
                        self._end_run(started, marks)
                        started = None
                if started is None:
                    time.sleep(0.02)
                else:
                    self._spin()
            if started is not None:
                self._end_run(started, marks)

    def _run_until(self, stop):
        """Run both motors forward, beam ignored, until stop is set."""
        print(FORWARD_MEANING)
        marks = (self.pick.steps, self.exit.steps)
        started = time.monotonic()
        self.pick.start()
        self.exit.start()
        try:
            while not stop.is_set():
                self._spin()
        finally:
            self._end_run(started, marks)

    def _end_run(self, started, marks):
        self.pick.off()
        self.exit.off()
        print(f"Stopped after {time.monotonic() - started:.1f} s: "
              f"pick {self.pick.mm_since(marks[0]):.0f} mm, exit {self.exit.mm_since(marks[1]):.0f} mm "
              "(calculated from steps).")

    def shutdown(self):
        self.pick.close()
        self.exit.close()
        self.beam.close()
