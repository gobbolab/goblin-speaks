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

Stops that session, then ends any other `goblin-speaks run` or `menu` still running, such as one left behind by a dropped SSH connection. Those would otherwise keep the GPIO pins claimed. A process that does not quit within 8 seconds is forced; if that happens, check that the motors are not still powered.

A menu or `run` that is told its terminal has closed stops any running test and exits by itself, within about 5 seconds at the most. A connection that drops without warning (Wi-Fi lost, laptop asleep) can go unnoticed by the Pi for a long time, and `stop` is the way to clear it.

```bash
goblin-speaks stop
```

Both work as the `goblin` user. From another account they use `sudo`, which may ask for your password.

### `check`

Checks the config file for mistakes without touching any hardware. Run it after editing the file, or on a copy before putting it on a machine.

```bash
goblin-speaks check
goblin-speaks check --config my-config.yml --strict
```

Each finding is an error or a warning, with its place in the file and often a suggestion. The exit code is 1 if there are errors, or any warnings with `--strict`. The same check runs when the machine starts, where an error stops the start; see [Config version and checking](configuration.md#config-version-and-checking) for what it covers.

### `migrate`

Brings the config file up to the current format version, keeping its comments and the old file as `config.yml.bak`. It does nothing if the file is already current, and refuses a file from a newer release.

```bash
goblin-speaks migrate
```

### `menu`

Opens the test screen, a full-screen console built from your config: run your sequences, test each component, tune servo angles and mouth movements, and edit settings.

```bash
goblin-speaks stop
sudo -u goblin -H goblin-speaks menu
```

If Goblin Speaks is already running, usually as the background service, the menu asks whether to stop it, and offers to start it again when you leave. It needs an interactive terminal and is keyboard only unless you pass `--mouse`.

Every key, screen and action is described on the [Menu](menu.md) page.

### `update`

Pulls the latest release of Goblin Speaks from GitHub and runs the installer script. It runs the setup script with `sudo`; installing the package restarts `goblin.service`.

```bash
goblin-speaks update
```

By default it installs the latest **stable** release. To follow every build instead, including pre-releases, set `update.channel` in the config; see [Updates](configuration.md#updates). A bad value stops the update before anything is downloaded. The installer is the copy that came with the installed package (`/opt/goblin-speaks/setup.sh`), so an update does not run code fetched from the repository's main branch; a machine installed before that was added downloads it once, in full, before running it.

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
