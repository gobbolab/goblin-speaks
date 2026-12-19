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

### `menu`

Opens the test screen, a full-screen console built from your config. If Goblin Speaks is already running, usually as the background service, the menu says so and asks whether to stop it (`y` stops it and carries on, anything else leaves it running and exits); only one copy can hold the motors and sensors. When you leave the menu it offers to start the service again (default yes), including when the menu could not start. The log at the bottom opens with the logo and the version, then a short summary of what was loaded: the components, the sound files in each bank, the activators and the sequences, plus any error or warning printed while loading. The log opens scrolled to the logo; `[` and `]` scroll it up and down (Page Up and Page Down belong to the focused list).

```
┌ Components ───────┐┌ Actions ───────────────────────────────┐
│ Sequences         ││ Beam Check (until stopped)             │
│ card_dispenser    ││ Pick Motor: Coil Check                 │
│ audio             ││ ...                                    │
└───────────────────┘├ Status ────────────────────────────────┤
                     │ beam clear   pick idle   exit idle     │
┌ Log ─────────────────────────────────────────────────────────┐
│ > Dispense One Card                     │
└──────────────────────────────────────────────────────────────┘
```

| Key | Does |
|---|---|
| Up, Down | Move in the current list |
| Enter | In Components: go to its actions. In Actions: run the highlighted one |
| Left, Right, Tab | Switch between the two lists |
| Esc | Stop the running action (or press Enter on it again), and any sound that is playing |
| q | Quit |

Left: **Sequences** (one *Play* action per sequence) and each component that offers tests. Right: the selected component's actions. Under them, a **Status** line is refreshed twice a second for components that report one (the card dispenser shows the beam, both motors and the last result). The **Log** shows everything the machine prints, including sequences started by a coin while you test. Only one action runs at a time.

Every component also has an **Edit Config** action, described below. The `audio` component also has **Edit Mouth Movements**, for [playing a sound and shaping how the mouth moves with it](audio-player.md#editing-mouth-movements).

Some actions run until stopped. While one runs it is marked with a square (■). A component that has only the older `test()` method gets one **Run test** action; the screen steps aside while it asks its questions in the terminal, then comes back.

The menu needs an interactive terminal: from a pipe or a script it prints a message and exits with an error. There is no text-only version.

```bash
goblin-speaks stop
sudo -u goblin -H goblin-speaks menu
```

Stop the machine first so that two copies are not using the same pins. Activators under `activators` stay live while the menu is open.

#### Editing settings

**Edit Config** opens a table of that component's settings: the name, the value in use, the default and what it does. Settings you have set in `config.yml` are shown in bold green; the rest show the default.

| Key | Does |
|---|---|
| Enter | Edit the highlighted setting. Type numbers, `true`/`false`, lists like `[17, 18, 27, 22]`, or text |
| a | Add a setting that is not listed |
| d | Reset to the default (removes it from the file) |
| s | Save to `/etc/goblin-speaks/config.yml` |
| Esc | Close (press twice to discard unsaved changes) |

Things to know:

- A value is rejected if its type does not match the default (a number where a list belongs, for example). Servo channels, pins, angles, pulse widths and distances are also held to sensible ranges. The same check runs when a component loads, so a hand-edited file with, say, `arm_pin: zero` is refused at start-up with the setting named, not later in the middle of a sequence.
- Saving reloads the components in the menu straight away: a running action is stopped, the pins are released and everything is rebuilt from the new file. If the new settings cannot load (a bad pin, say), the previous file is restored and loaded again, and the log says so. The background service is a separate process: run `goblin-speaks stop` then `goblin-speaks start` to apply the change there.
- Saving rewrites the whole file **without its comments** and keeps the previous copy as `config.yml.bak`. The new file is written beside the old one and renamed over it, so a power cut mid-save cannot leave half a file.
- The package gives the `goblin` account the `/etc/goblin-speaks` folder and its `config.yml`, so the menu can save and keep a backup beside it. On a machine set up before that, a save is refused with a hint: run `sudo chown goblin /etc/goblin-speaks /etc/goblin-speaks/config.yml` once (installing an update does it too), or open the menu with `sudo`.
- All built-in components list every setting with its default, so unset ones show the default value. A plugin appears with the keys already in your file unless it defines `config_fields()`; add others with `a`. `type` and `class` are not editable here.
- Sequences and activators are edited in the file directly.

The animatronic body (`gs_body`) offers these actions:

| Action | What it does |
|---|---|
| Arm Sweep | Moves the arm from `arm_start` to `arm_end` and back once. |
| Arm Start | Moves the arm to `arm_start` and leaves it there. |
| Arm End | Moves the arm to `arm_end` and leaves it there. |
| Mouth Open | Moves the mouth to `mouth_open_angle` and leaves it there. |
| Mouth Close | Moves the mouth to `mouth_closed_angle` and leaves it there. |
| Mouth Flap | Flaps the mouth until you press Enter or Esc, then closes it. |
| Arm and Mouth Test | The arm sweep for `arm_test_duration` seconds, then the flapping mouth for `mouth_test_duration` seconds. |
| I2C Check | Looks at the servo board the way `i2cdetect -y 1` does, and further: it lists the devices on the I2C bus, finds the board (a PCA9685, address 0x40) and reads its PWM frequency, whether it is asleep, and the pulse it is sending to the arm and mouth channels. A board that shows 200 Hz or asleep has been reset since the program set it up, usually by the servos' power dropping out. A channel with "no pulse" has been sent nothing since then. It cannot tell whether a servo is plugged in. |
| Set Mouth Angles | Moves the mouth servo a degree at a time to find `mouth_closed_angle` and `mouth_open_angle` (keys below). |
| Set Arm Angles | The same for the arm, to find `arm_start` and `arm_end`. |
| Lip-Sync | Opens a picker: first the sound banks that make mouth tracks (banks with `mouth_tracks` off are left out), then the sounds in the one you choose. Enter on a sound plays it and moves the mouth with it, as a sequence does. Esc goes back from a bank's sounds to the banks. Use it to judge the sync and tune `mouth_sync_offset` (save the setting and try again). A sound with no mouth track makes the mouth flap, and the picker marks it. |

**Setting the servo angles.** Set Mouth Angles and Set Arm Angles open a screen that names the servo and the channel the config expects it on (`mouth_pin` or `arm_pin`), with the angle in large digits, a gauge from 0 to 180 degrees showing where the servo is and the angles you have marked, and the keys listed at the bottom:

| Key | Does |
|---|---|
| Left / Right | Move 1 degree down / up. |
| Down / Up | Move 10 degrees. |
| `g` | Type an angle and press Enter to go there; Esc cancels the typing. |
| `c` / `o` (mouth) or `s` / `e` (arm) | Mark the current angle as closed / open, or start / end. |
| `t` | Swap between the two marked angles, to check them. |
| Enter | Save the marked angles to the config and close. |
| Esc | Close without saving. If angles are marked, it asks first; Esc again throws them away. |

The servo is not told an angle until the first move, so it does not jump when you open the screen; the screen says so until then. Pressing Enter writes the marked values (for example `mouth_closed_angle` and `mouth_open_angle`) under the component in `/etc/goblin-speaks/config.yml`, the same way Edit Config does: the file is rewritten without its comments and the previous copy is kept as `config.yml.bak`. The components then reload, so the new angles are in use at once; the servo stays where you left it. The log lists what was saved next to the old values. If the file cannot be written, the log says why and lists the values so you can enter them by hand. Take care not to push a servo against its stop, which can strain it; approach each limit in single degrees.

The status line shows each servo's channel and last angle. The lip-sync test cannot be interrupted; it ends with the sound.

**The mouse and a dropped connection.** The menu is keyboard only; it does not turn on the mouse unless you run `goblin-speaks menu --mouse`. A full-screen program asks your terminal for special modes, such as sending a code for every mouse movement, and switches them off when it exits. If the connection breaks (SSH dropping, a closed laptop), the switch-off never arrives, and the terminal then fills with text like `[<35;129;18M` when you move the mouse. The menu therefore asks for as little as it can, and it sends the switch-off codes again when it ends. Nothing can reach a terminal that is already disconnected, so if one does go wrong, type `reset` and press Enter (it works even with the junk on screen), or run `printf '\033[?1000l\033[?1003l\033[?1006l\033[?1015l\033[?1004l\033[?2004l'` in the terminal. There is no need to close it. The `--mouse` option turns clicking on, at the price of that risk.

The dispenser's actions depend on the class. `single_stepper` asks how many items to dispense. `two_motor_card` offers [hardware checks](../hardware/two-motor-card-dispenser/calibration.md#first-run).

### `update`

Pulls the latest release of Goblin Speaks from GitHub and runs the installer script. It runs the setup script with `sudo`; installing the package restarts `goblin.service`.

```bash
goblin-speaks update
```

By default it installs the latest **stable** release. To follow every build instead, including pre-releases, set `update.channel` in the config; see [Updates](configuration.md#updates). A bad value stops the update before anything is downloaded.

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
