---
layout: default
title: CLI
description: Command-line interface reference for the Goblin Speaks software.
---

# CLI

The Goblin Speaks software uses [typer](https://typer.tiangolo.com/) to provide a command-line interface. The CLI is the primary way to interact with the machine.

## Commands

### `run`

Starts the machine and waits for an activator. It exits if no activators are configured.

```bash
goblin-speaks run
```

### `start`

Starts the machine in the background, in the `goblin` tmux session that `goblin.service` also uses.

```bash
goblin-speaks start
```

It reports if the application exits within a few seconds. Watch a running machine with `tmux a` as `goblin`, and leave it with `Ctrl+B` then `D`.

### `stop`

Stops that session.

```bash
goblin-speaks stop
```

Both work as the `goblin` user. From another account they use `sudo`, which may ask for your password.

### `menu`

Opens the test screen, a full-screen console built from your config:

```
┌ Components ───────┐┌ Actions ───────────────────────────────┐
│ Sequences         ││ Watch the beam                         │
│ card_dispenser    ││ Pick motor: one coil at a time         │
│ audio             ││ ...                                    │
└───────────────────┘├ Status ────────────────────────────────┤
                     │ beam clear   pick idle   exit idle     │
┌ Log ─────────────────────────────────────────────────────────┐
│ > Dispense one card and print the result                     │
└──────────────────────────────────────────────────────────────┘
```

| Key | Does |
|---|---|
| Up, Down | Move in the current list |
| Enter | In Components: go to its actions. In Actions: run the highlighted one |
| Left, Right, Tab | Switch between the two lists |
| Esc | Stop the running action (or press Enter on it again) |
| q | Quit |

Left: **Sequences** (one *Play* action per sequence) and each component that offers tests. Right: the selected component's actions. Under them, a **Status** line is refreshed twice a second for components that report one (the card dispenser shows the beam, both motors and the last result). The **Log** shows everything the machine prints, including sequences started by a coin while you test. Only one action runs at a time.

Some actions run until stopped. While one runs it is marked with a square (■). A component that has only the older `test()` method gets one **Run test** action; the screen steps aside while it asks its questions in the terminal, then comes back.

If the terminal is not interactive (a pipe, for example), or you pass `--plain`, you get the older numbered menu instead, with one numbered entry per sequence and component and `0` to exit.

```bash
goblin-speaks stop
sudo -u goblin -H goblin-speaks menu
```

Stop the machine first so that two copies are not using the same pins. Activators under `activators` stay live while the menu is open.

The dispenser's actions depend on the class. `single_stepper` asks how many items to dispense. `two_motor_card` offers [hardware checks](../hardware/two-motor-card-dispenser/calibration.md#first-run).

### `update`

Pulls the latest release of Goblin Speaks from GitHub and runs the installer script. It runs the setup script with `sudo`; installing the package restarts `goblin.service`.

```bash
goblin-speaks update
```

### `plugin`

Generates a skeleton plugin file for a given component type. This creates a new Python file in the plugins directory with stub implementations of all required abstract methods.

```bash
goblin-speaks plugin <component_type> <name>
```

**Arguments:**

| Argument | Description |
|---|---|
| `component_type` | The type of component to create. One of: `dispenser`, `activator`, `animatronic` |
| `name` | The name for the plugin in snake_case (e.g. `my_dispenser`) |

**Example:**

```bash
goblin-speaks plugin dispenser my_card_dispenser
```

This creates a file at `~/.goblin-speaks/plugins/dispenser/my_card_dispenser.py` with a `MyCardDispenser` class that extends `Dispenser` and includes stubs for all required methods.
