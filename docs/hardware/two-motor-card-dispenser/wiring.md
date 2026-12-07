---
layout: default
title: Wiring
description: GPIO, power and IR sensor wiring for the two-motor card dispenser.
---

# Wiring

!!! info "Status: revision 10 built and running"
    Revision 10 has been printed and assembled, and the builder reports that it deals multiple
    cards "pretty consistently" with the latest follower weight. That is one build's report, not a
    measured success rate. The motor timing and card-length figures are still calculated, not
    measured. The step pictures and the exploded view still show revision 9 where the gate and follower differ; the animations show revision 10. See [Revision 10](revision-10.md).

## Connections

GPIO numbers are **BCM** numbers, not header pin positions. The default pins leave I2C (2 and 3) free for a servo board and GPIO 21 for a coin reader. You can change them in the [config](../../software/component-classes/two-motor-card.md#configuration).

The pick motor uses GPIO 17, 18, 27 and 22, the same as `single_stepper`, so an existing driver board can stay wired. Do not give anything else those pins.

| BCM GPIO | Header pin | Connects to |
|---|---|---|
| 17, 18, 27, 22 | 11, 12, 13, 15 | Pick motor driver, IN1 to IN4 |
| 5, 6, 12, 13 | 29, 31, 32, 33 | Exit motor driver, IN1 to IN4 |
| 16 | 36 | Phototransistor collector |
| Ground | any ground pin | Phototransistor emitter, IR LED cathode, driver board negative |
| 5 V rail | not a GPIO | IR LED anode, through the 220 Ω resistor. Always on |

## Power

!!! danger "Do not run both motors from the Pi's 5 V pins"
    Two 28BYJ-48 motors draw about 0.4 A (estimated) on top of everything else on the Pi.
    Power the driver boards from a **separate 5 V supply** and join its ground to a Pi ground
    pin (**common ground**). Never power the motors from a microcontroller board's 5 V pin.

Connect the supply's 5 V to the positive power pin of each ULN2003 board, and its ground to the negative pin of each board and to the Pi.

## IR beam

The **clear** LED is the emitter (gate bridge, top). The **dark** part is the phototransistor receiver (receiver bar, bottom).

```text
5 V ── 220 Ω ── IR LED ── GND
GPIO 16 ── collector [phototransistor] emitter ── GND
```

The software turns on the Pi's internal pull-up on the beam pin. The pin reads **low while the phototransistor sees light** and **high while a card blocks it**. Check your parts' datasheet or listing for which leg is which.

Shield the receiver from room light. The open front lets more light in, so check the receiver where the dealer will run.

## Mounting the driver boards

The design has no mounts for the ULN2003 boards. Fix them wherever your cabinet allows.
