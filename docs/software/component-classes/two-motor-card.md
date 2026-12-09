---
layout: default
title: TwoMotorCardDispenser Class
description: The built-in class for the two-motor, IR-sensing card dispenser.
---

# `TwoMotorCardDispenser` Class

[`TwoMotorCardDispenser`](https://github.com/gobbolab/goblin-speaks/blob/main/src/dispenser/two_motor_card.py) implements the [`Dispenser`](dispenser-interface.md) interface for the [two-motor card dispenser](../../hardware/two-motor-card-dispenser/index.md). Its config class name is `two_motor_card`.

!!! info "Status: revision 10 built and running"
    Revision 10 has been printed and assembled, and the builder reports that it deals multiple
    cards "pretty consistently" with the latest follower weight. That is one build's report, not a
    measured success rate. The motor timing and card-length figures are still calculated, not
    measured. The pictures and animations show revision 10. See [Revision 10](../../hardware/two-motor-card-dispenser/revision-10.md).

## How It Works

Each card is one cycle:

1. If the beam is already blocked, stop and report a jam. Nothing moves.
2. Run the exit rollers 2 mm.
3. Run the pick roller until a card blocks the beam. After `pick_limit_mm` of pick travel with no card, report `no card`.
4. Keep picking for `pick_after_mm` so the exit rollers have the card, then stop the pick motor.
5. While the beam stays blocked, count exit roller travel. After `clear_limit_mm`, report `jam`.
6. The card has passed when the beam stays clear for `beam_clear_grace_mm` of exit travel. If it blocks again before then, that was a flicker and the card continues.
7. Card length is the travel up to the first clear, minus `length_offset_mm`.
8. Run the exit rollers `eject_mm` past that point, then classify the length.

The coils are released after every cycle, including when it ends with an error or Ctrl-C.

The class uses [gpiozero](https://gpiozero.readthedocs.io/) rather than the framework's `motor.Stepper`, because both motors must step at the same time while the beam is watched, and `Stepper` moves one motor and blocks until it finishes.

## Wiring

BCM numbers. See [Wiring](../../hardware/two-motor-card-dispenser/wiring.md) for power and the IR parts.

| Config key | Default | Connects to |
|---|---|---|
| `pick_pins` | `[17, 18, 27, 22]` | Pick motor driver IN1–IN4 |
| `exit_pins` | `[5, 6, 12, 13]` | Exit motor driver IN1–IN4 |
| `beam_pin` | `16` | Phototransistor collector (emitter to ground, internal pull-up) |

## Configuration

You can also change these from the test screen: select the dispenser and choose **Edit Config** ([details](../cli.md#editing-settings)).

All keys are optional and go under the component's entry.

```yaml
components:
  card_dispenser:
    type: dispenser
    class: two_motor_card
```

| Key | Default | Description |
|---|---|---|
| `pick_pins` | `[17, 18, 27, 22]` | Four BCM pins, IN1 to IN4, pick motor |
| `exit_pins` | `[5, 6, 12, 13]` | Four BCM pins, IN1 to IN4, exit motor |
| `beam_pin` | `16` | BCM pin of the IR receiver |
| `pick_direction` | `-1` | `1` or `-1`; flip if the pick roller runs backwards |
| `exit_direction` | `1` | `1` or `-1`; flip if the exit rollers run backwards |
| `step_rate` | `400` | Top speed, full steps per second |
| `acceleration` | `1500` | Ramp, full steps per second squared |
| `card_length_mm` | `88.9` | Expected card length |
| `length_tolerance_mm` | `4.0` | Allowed error either way |
| `length_offset_mm` | `4.6` | Subtracted from the measured travel. Calibrate this |
| `pick_limit_mm` | `40` | Pick travel before giving up with `no card` |
| `pick_after_mm` | `12` | Extra pick travel after the beam blocks |
| `clear_limit_mm` | `140` | Exit travel with the beam blocked before `jam` |
| `beam_clear_grace_mm` | `3` | Exit travel the beam must stay clear to count as the end of the card. Shorter clears are ignored as flicker |
| `eject_mm` | `20` | Exit travel after the card clears the beam; `3` holds the card |
| `debug` | `false` | Print a [timeline](#debug-timeline) after each card |
| `dispense_delay` | `1.0` | *(Base Dispenser)* Seconds between cards when `count` is more than 1 |

Distances use calculated figures of 27.03 steps per mm (pick) and 16.22 (exit). Neither these nor the default offset have been measured. See [calibration](../../hardware/two-motor-card-dispenser/calibration.md#calibrate).

## Debug Timeline

With `debug: true`, each card prints a timeline of motor starts and stops, beam changes, the length calculation and the result. **Dispense one card** in the test menu always shows it.

Each row has the time since the cycle began and the travel of each roller. Travel is calculated from the steps sent to the motor, not measured, so it does not show slip or a stall. The table is printed after the motors stop, so that printing does not disturb their timing.

For the service, view it by [attaching to the application terminal](../raspberry-pi-setup.md#accessing-the-application-terminal).

## Methods

### `dispense(count=1)`

Deals `count` cards, waiting `dispense_delay` between them. It does not stop early after a failed card, and returns nothing. Each card prints a result line, and the latest result is kept in `last_result`.

### `test()`

An interactive submenu, used by `goblin-speaks menu --plain`: watch the beam, energise one coil at a time on either motor, move either motor forward then back, deal one card, run both motors until you stop them (without using the beam), or go back. See [First run](../../hardware/two-motor-card-dispenser/calibration.md#first-run).

### `test_actions()` and `status()`

What the [test screen](../cli.md#menu) uses: the same checks as fixed-distance actions, and a status line showing the beam, both motors and the last result.

### `shutdown()`

Releases the coils and closes the pins.

## Results

| Printed result | `last_result` | Meaning |
|---|---|---|
| `dealt (length … mm)` | `dealt` | Length within tolerance |
| `long read (length … mm)` | `long read` | Longer than expected. Most often a card slipping in the rollers while it works its way out; occasionally a second card following it. The beam cannot tell these apart, so the card is ejected either way |
| `short read (length … mm)` | `short read` | Shorter than expected |
| `no card` | `no card` | Nothing reached the beam |
| `jam, beam already blocked` | `jam, beam already blocked` | The beam was blocked before starting; nothing moved |
| `jam` | `jam` | The beam stayed blocked too long |

Each line starts with `Card dispenser:`. See [Troubleshooting](../../hardware/two-motor-card-dispenser/troubleshooting.md).
