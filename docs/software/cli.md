---
layout: default
title: CLI
description: Command-line interface reference for the Goblin Speaks software.
---

# CLI

The Goblin Speaks software uses [typer](https://typer.tiangolo.com/) to provide a command-line interface. The CLI is the primary way to interact with the machine.

## Commands

### `run`

Starts the machine and waits for an activator. It also serves the [web page](web-ui.md) unless `web.enabled` is false. It exits if no activators are configured.

The exit code tells the [launcher](raspberry-pi-setup.md#crash-recovery) what to do: 0 means stopped on purpose, 1 a problem a restart cannot fix (a config error, pins in use), and 70 a crash, which the launcher restarts.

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

`goblin.service` runs `stop` before it starts, so a copy started by hand is replaced by the service's own. That covers a restart, a reboot and the end of an update.

### `logs`

```bash
goblin-speaks logs              # the latest 100 lines
goblin-speaks logs -n 500       # more
goblin-speaks logs -n 0         # the whole log
goblin-speaks logs -f           # keep showing new lines; Ctrl+C to stop
goblin-speaks logs --path       # where the file is
```

Shows the **latest** lines of the machine's log (the end of the file, not the start): everything the launcher and the application print, with the time of each line, including the reason for a crash or for a start that failed. The log is kept when the tmux session ends, so you can read it after the fact. It is `/var/log/goblin-speaks/goblin.log` (override with `GOBLIN_LOG_FILE`), written when the machine is started by `goblin.service` or `goblin-speaks start`; a run from a terminal only prints to the screen. It is rotated weekly, and when it passes 5 MB, with four old files kept (`goblin.log.1` and so on).

### `stats`

Shows how many times the machine has played: today, the last 7 days, in total, per sequence, when it last played, and how many plays since the cards were last refilled.

```bash
goblin-speaks stats
goblin-speaks stats --since 7d
goblin-speaks stats --csv > plays.csv
goblin-speaks stats --mark refill
```

`--since` takes a date (`2026-12-01`), a date and time, or a number of days (`7d`). `--csv` prints every play instead of the summary. `--mark refill` records that you refilled the cards, and the summary then counts plays since that moment.

Every play is a row in `/var/lib/goblin-speaks/plays.db` (SQLite), written to disk before the sequence starts, so a power cut does not lose it. A play that was running when the power went is marked `interrupted` the next time the machine starts. A trigger that arrives while another sequence is playing is recorded as `ignored` and not counted. Times are stored in UTC and shown in local time. If the clock was not synchronised when a play happened (a Pi without a network has no clock), the summary says so. If the log cannot be written, the machine keeps playing and prints one warning. The menu shows the counts on the Sequences screen. Run `stats` as the `goblin` user: `sudo -u goblin goblin-speaks stats`.

### `backup` and `restore`

Save everything a machine holds in one zip, and put it back. See [Backups and updates](backup-and-updates.md).

```bash
goblin-speaks backup [FOLDER_OR_FILE] [--no-sounds]
goblin-speaks restore FILE [--only config|sounds|plugins|data] [--yes]
```

### `web-password`

Sets the password for the [web page](web-ui.md). It asks twice and saves a hash under `web.password_hash`. Set `web.auth: password` in the config to have the page ask for it.

```bash
goblin-speaks web-password
```

### `check`

Checks the config file for mistakes without touching any hardware. Run it after editing the file, or on a copy before putting it on a machine.

```bash
goblin-speaks check
goblin-speaks check --config my-config.yml --strict
```

Each finding is an error or a warning, with its place in the file and often a suggestion. The exit code is 1 if there are errors, or any warnings with `--strict`. The same check runs when the machine starts, where an error means nothing is loaded (the [web page](web-ui.md#when-the-config-is-wrong) still starts, to fix it); see [Config version and checking](configuration.md#config-version-and-checking) for what it covers.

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
goblin-speaks update --list
goblin-speaks update --version v1.2.3
goblin-speaks update --previous
```

`--list` shows the releases, `--version` installs a named one (newer or older) and `--previous` the one installed before this. Both ask first unless given `--yes`. With `update.pin` set, a plain `update` installs the pinned release. The config and play log are saved before anything is installed. See [Backups and updates](backup-and-updates.md).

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
