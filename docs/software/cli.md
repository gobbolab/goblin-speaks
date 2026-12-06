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

Opens an interactive, numbered test menu. It is built from your config, so the numbers depend on what you have declared:

| Menu entry | Listed for |
|---|---|
| Play Sequence (name) | Each sequence in `sequences` |
| Test Animatronic (name) | Each animatronic |
| Test Dispenser (name) | Each dispenser |
| Test Audio (audio) | Always. Opens a submenu with one entry per sound bank |
| Test Activator (name) | Activators declared under `components` (not those under `activators`) |
| `0` Exit | Always |

```bash
goblin-speaks stop
sudo -u goblin -H goblin-speaks menu
```

Stop the machine first so that two copies are not using the same pins. Activators under `activators` stay live while the menu is open.

**Test Dispenser** depends on the class. `single_stepper` asks how many items to dispense. `two_motor_card` opens a submenu of [hardware checks](../hardware/two-motor-card-dispenser/calibration.md#first-run).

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
