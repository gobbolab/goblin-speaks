---
layout: default
title: Dispenser Interface
description: Details on the Dispenser abstract base class.
---

# `Dispenser` Interface

The [`Dispenser`](https://github.com/gobbolab/goblin-speaks/blob/main/src/dispenser/base.py) interface provides the core abstraction for all dispensers in the Goblin Speaks framework. 

All dispensers inherit from this abstract base class and implement its required methods. The built-in implementations are:

| Config `class` | Class | Hardware |
|---|---|---|
| `single_stepper` | [`SingleStepperDispenser`](single-stepper-dispenser.md) | One stepper motor |
| `two_motor_card` | [`TwoMotorCardDispenser`](two-motor-card.md) | Two stepper motors and an IR beam (running on one built dispenser) |

## Template Method: `dispense(count=1)`

The `Dispenser` base class provides a concrete `dispense()` method which handles the logic for dispensing multiple items. 

If `count` is greater than 1, it will loop `count` times, calling the abstract `_dispense_one()` method on each iteration, and pausing for `dispense_delay` seconds between each item. 

## Required Methods

Custom implementations must provide the following method:

### `_dispense_one()`
Performs the actual hardware action to dispense a single item. This is called internally by the `dispense()` template method.

## Optional Method: `test()`

Used by the [test screen](../cli.md#menu) as a single **Run test** action, for a component that has no `test_actions()`. The base version asks how many items to dispense and calls `dispense()`. Override it to offer hardware checks.

## Optional Methods: `test_actions()`, `status()` and `config_fields()`

For a richer entry in the test screen, add either or both:

```python
from test_actions import Action

class MyDispenser(Dispenser):
    def test_actions(self):
        return [
            Action("Dispense one", lambda: self.dispense(1)),
            Action("Run until stopped", self._run_until, stoppable=True),   # called as func(stop_event)
        ]

    def status(self):
        return "sensor clear"      # one short line, refreshed twice a second
```

`config_fields()` lists the settings the editor offers, as `(key, default, description)`:

```python
    def config_fields(self):
        return [("dispense_steps", 2048, "Steps to dispense one item")]
```

Actions run in a background thread. Anything they print appears in the log pane. A stoppable action receives a `threading.Event` and must return soon after it is set. Take care to release your hardware when an action ends. Without `test_actions()`, the screen falls back to `test()`.

A component that needs to work with another one in its tests can declare `def test_actions(self, components=None)`. The screen then passes a dictionary of every component by name, including the `audio` player. The `gs_body` uses this to offer a lip-sync test for each sound bank. Components that do not declare the argument are called as before.

## Configuration

The base `Dispenser` class reads `dispense_delay` from the component's config prefix. When a component is declared in the `components` section (the normal case), this key lives directly under that component's entry:

```yaml
components:
  card_dispenser:
    type: dispenser
    class: single_stepper
    dispense_delay: 1.0
```

| Config Key | Default | Description |
|---|---|---|
| `dispense_delay` | `1.0` | Number of seconds to pause between dispenses if the player calls `dispense(count)` where `count` is greater than 1. |
