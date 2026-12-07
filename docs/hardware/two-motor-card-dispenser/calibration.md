---
layout: default
title: Software and Calibration
description: Configure, check and calibrate the two-motor card dispenser.
---

# Software and Calibration

!!! info "Status: revision 10 built and running"
    Revision 10 has been printed and assembled, and the builder reports that it deals multiple
    cards "pretty consistently" with the latest follower weight. That is one build's report, not a
    measured success rate. The motor timing and card-length figures are still calculated, not
    measured. The step pictures and the exploded view still show revision 9 where the gate and follower differ; the animations show revision 10. See [Revision 10](revision-10.md).

The dispenser uses the built-in [`two_motor_card`](../../software/component-classes/two-motor-card.md) class; no plugin is needed. If your installed version does not list it, [update](../../software/cli.md#update) first.

## Configure

In `/etc/goblin-speaks/config.yml`, replace the `card_dispenser` entry under `components` with this. Sequences that call `card_dispenser.dispense` need no change.

```yaml
components:
  card_dispenser:
    type: dispenser
    class: two_motor_card
    pick_pins: [17, 18, 27, 22]   # BCM numbers, to IN1..IN4 of the pick board
    exit_pins: [5, 6, 12, 13]     # IN1..IN4 of the exit board
    beam_pin: 16                  # phototransistor collector
    pick_direction: -1            # flip a sign if that roller runs backwards
    exit_direction: 1
    length_offset_mm: 4.6         # raise if single cards read longer than 88.9
    eject_mm: 20                  # 20 drops the card out; 3 holds it in the rollers
```

## First run

Stop the service so nothing else holds the pins, then open the test menu:

```bash
sudo systemctl stop goblin.service
sudo -u goblin -H goblin-speaks menu
```

Select **card_dispenser**, press Enter, and work through its actions in this order:

| Order | Test | What to look for |
|---|---|---|
| 1 | Beam Check | CLEAR, then BLOCKED with a card in the gap, then CLEAR |
| 2 | Pick Motor and Exit Motor: Coil Check | The shaft twitches on each of IN1 to IN4 rather than spinning |
| 3 | Pick Motor: Move Test | The roller drives forward. On the way back it is expected to stay still or only drag |
| 4 | Exit Motor: Move Test | Forward, then back |
| 5 | Dispense One Card | A result line, ideally `dealt` |

**Forward** means the top surface of the roller moves toward the front (the direction a card travels). The pick roller has a one-way bearing and turns freely by hand in the feed direction, so judge its direction while the motor drives it.

The motor tests run slowly (100 steps per second), move 10 mm forward then 10 mm back, and release the coils afterwards. **Beam Check** keeps going until you stop it, and its CLEAR and BLOCKED changes appear in the log with the time they happened. Esc stops a running test. With `menu --plain` the same tests are a numbered submenu that asks for a distance (at most 40 mm); Ctrl-C stops a running test there.

**Run Both Motors** ignores the beam, which is useful if the IR parts are not working yet. Press Enter on it to start and Enter again (or Esc) to stop. It runs at normal speed and keeps feeding cards until you stop it.

When you have finished:

```bash
sudo systemctl start goblin.service
```

**Dispense one card** also prints a [timeline](../../software/component-classes/two-motor-card.md#debug-timeline) of when each motor started and stopped and when the beam changed.

## Calibrate

!!! note "Starting values are calculated, not measured"
    Steps per mm (27.03 pick, 16.22 exit, from 2038 steps per revolution, a 24 mm pick roller
    and a 20 mm exit roller with 2:1 gearing), the 4.6 mm card length offset and the deal time of
    roughly 6 seconds all come from calculation.

1. **Direction.** If a roller runs backwards, flip the sign of `pick_direction` or `exit_direction`.
2. **Gate.** Start with the gate low. Turn both gate screws clockwise together, a little at a time and by the same amount, until one card slides under it with light drag.
3. **Card length.** Deal ten single cards. Each should read about 88.9 mm. Raise `length_offset_mm` if they read long, lower it if they read short.
4. **Ejection.** `eject_mm: 20` drops the card out; `3` holds it in the rollers.
5. **Timing.** A deal should take about 6 seconds by calculation.

Restart the test menu after editing the config so the new values load. The steps-per-mm figures are fixed in the code; the length offset is what you adjust to correct the reading.

Finish with the [final checks](assembly.md#final-checks).
