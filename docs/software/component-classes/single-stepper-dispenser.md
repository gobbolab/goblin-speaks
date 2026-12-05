---
layout: default
title: SingleStepperDispenser Class
description: Details on the software implementation of a single stepper motor dispenser.
---

# `SingleStepperDispenser` Class

The [`SingleStepperDispenser`](https://github.com/gobbolab/goblin-speaks/blob/main/src/dispenser/single_stepper.py) class implements the [`Dispenser`](https://github.com/gobbolab/goblin-speaks/blob/main/src/dispenser/base.py) interface and controls a single stepper motor to dispense items.

## How It Works

When `dispense()` is called, the motor executes a two-phase motion:

1. **Forward stroke** — drives the motor backward (from the motor's perspective) for `dispense_steps` steps, pushing a single item out
2. **Retract** — drives the motor forward for `retract_steps` steps which is useful to retract a second item which may have been grabbed by the dispense step and pushed slightly forward after the first item was fully dispensed.

## GPIO Pin Wiring

The stepper motor is driven via the ULN2003 board, which connects to four GPIO pins on the Raspberry Pi. The pin assignments are:

| Config Key | Default GPIO Pin | ULN2003 Input |
|---|---|---|
| `pin_1` | `D17` | IN1 |
| `pin_2` | `D18` | IN2 |
| `pin_3` | `D27` | IN3 |
| `pin_4` | `D22` | IN4 |

!!! warning "Keep the default pins"
    The pin keys cannot currently be set from `config.yml`: the code passes the value straight to
    CircuitPython's `DigitalInOut`, which needs a `board` pin object, so a number or string from
    YAML raises an error at startup. Because the dispenser uses GPIO 17, do not give an activator that pin.

## Configuration

When declared in the `components` section (the normal case), all settings go directly under the component's entry. All keys are optional — the defaults listed below will be used if a key is absent.

```yaml
components:
  card_dispenser:
    type: dispenser
    class: single_stepper
    dispense_delay: 1.0       # seconds between dispenses when count > 1 (base Dispenser)
    dispense_steps: 2048   
    retract_steps: 512     
    step_delay: 0.002     
```

| Key | Default | Description |
|---|---|---|
| `dispense_steps` | `2048` | Number of stepper steps for the forward stroke. 2048 steps = one full revolution of the 28BYJ-48 in full-step mode. Adjust if your mechanism needs more or less travel. |
| `retract_steps` | `512` | Number of steps to retract after dispensing. Reduces drag on remaining items and prevents double-feeds. |
| `step_delay` | `0.002` | Delay in seconds between each motor step. Lower values = faster motor movement. Going too low may cause the motor to stall. |
| `dispense_delay` | `1.0` | *(Base Dispenser)* Seconds to wait between dispenses when multiple items are requested. Defined in the base `Dispenser` class and applies to all dispenser types. |

## Methods

### `dispense(count=1)`
Dispenses `count` items by running the full forward stroke followed by the retract. If more than one item is being dispensed, it will wait `dispense_delay` seconds between each dispense. This is the method called by the player during the fortune-telling sequence.
