---
layout: default
title: Two-Motor Card Dispenser
description: A front-to-back, single-card dealer with two stepper motors and an IR beam sensor.
---

# Two-Motor Card Dispenser

!!! warning "Status: not yet run on hardware"
    The mechanism was designed and checked in CAD (collision sweeps and geometry checks).
    The fit-test coupon has been printed and a dispenser assembled, but it has **not yet been
    run on the machine**. The software has not been run on a Raspberry Pi, only with simulated pins.

A 3D-printed dealer for poker-sized cards. A **pick roller** feeds one card from the hopper under an adjustable gate, **exit rollers** carry it out the front, and an **IR beam** between them lets the software see the card, measure its length and report a double feed, a missing card or a jam. It is driven by two 28BYJ-48 motors and the built-in [`two_motor_card`](../../software/component-classes/two-motor-card.md) class.

![The card dealer with its parts pulled apart and labelled](img/full.jpg)

## Build guide

1. [Bill of Materials](bom.md)
2. [Printing](printing.md)
3. [Assembly Steps](assembly.md), with the [Animations](animations.md)
4. [Wiring](wiring.md)
5. [Software and Calibration](calibration.md)
6. [Troubleshooting](troubleshooting.md)

## Size and mounting

| | |
|---|---|
| Size | 131.5 mm deep, 99.6 mm high, 119.5 mm wide |
| Mounting holes | 3.2 mm across, 87.1 mm apart; 44.35 mm above and 42.75 mm below the card floor, 2.0 mm off card centre toward the motor side |
| Compared with the older frame | 102.9 mm deep and 99.6 mm high |

## Limits to expect

- Capacity is two decks: a stack of about 31 to 33 mm at 0.30 mm a card. Sleeved cards are not allowed for.
- The pick motor's ability to feed under two decks is **estimated, not tested**. If it stalls with a full hopper, take out ballast.
- About 14 mm of each card stays behind the front face when the rollers release it.
- Exit torque after the 2:1 gearing is roughly half the motor's, about 17 mN·m.
