---
layout: default
title: Menu
description: Full reference for the Goblin Speaks test menu, the full-screen console for testing and configuring a machine.
---

# Menu

`goblin-speaks menu` opens a full-screen console built from your config. Use it to test each component, play your sequences, tune servo angles and mouth movements, and edit settings, without touching the YAML by hand.

```bash
goblin-speaks stop
sudo -u goblin -H goblin-speaks menu
```

The menu needs an interactive terminal: from a pipe or a script it prints a message and exits with an error. It is keyboard only; see [the mouse and a dropped connection](#the-mouse-and-a-dropped-connection).

## Starting and leaving

Only one copy of Goblin Speaks can hold the motors and sensors. If another one is already running, usually the background service, the menu says so and asks whether to stop it: `y` stops it and carries on; anything else leaves it running and exits. The menu also ignores itself and its own parent processes when it looks. Run from inside the service's own tmux session (`tmux a`), it refuses instead, because stopping the service would close that very terminal: leave it with `Ctrl+B` then `D` first.

When you leave the menu (`q`), and also if it could not start, it offers to start the service again. The default is yes.

Activators under `activators` stay live while the menu is open, so a coin or button press runs its sequence and shows in the log.

## Layout

```
┌ Components ───────┐┌ Actions ───────────────────────────────┐
│ Sequences         ││ Beam Check (until stopped)             │
│ card_dispenser    ││ Pick Motor: Coil Check                 │
│ audio             ││ ...                                    │
└───────────────────┘├ Status ────────────────────────────────┤
                     │ beam clear   pick idle   exit idle     │
┌ Log ─────────────────────────────────────────────────────────┐
│ > Dispense One Card                                          │
└──────────────────────────────────────────────────────────────┘
```

| Area | Shows |
|---|---|
| **Components** (left) | **Sequences**, if any are configured, then each component that offers tests, including the built-in `audio`. |
| **Actions** (right) | The actions of the highlighted component. The last one is always **Edit Config**. |
| **Status** | One line of live state, refreshed twice a second, for components that report one. The card dispenser shows the beam, both motors and the last result; the animatronic body shows each servo's channel and last angle. Components with nothing to report show `-`. |
| **Log** | Everything the machine prints, including sequences started by an activator while you test, and what each action started and finished. Holds the last 2000 lines. |

### The log's opening

The log opens with the version, then a short summary of what was loaded: the components and their classes, the sound files in each bank (and whether the bank makes mouth tracks), the activators and the sequences. Any error or warning printed while loading follows under **While loading**; the rest of the loading output is left out. See [Scrolling the log](#scrolling-the-log) to read back through it.

## Keys

| Key | Does |
|---|---|
| Up, Down | Move in the current list |
| Enter | In Components: go to its actions. In Actions: run the highlighted one. On a running stoppable action: stop it |
| Left, Right | Switch between the two lists |
| Tab | Cycle Components, Actions, Log. With the log focused, Up, Down, Page Up and Page Down scroll it |
| Esc | Stop the running action, and any sound that is playing |
| `[` , `]` | Scroll the log up / down a page, from any pane |
| q | Quit. Stops the running action and any sound first |

### Scrolling the log

The log follows new output. To read back, press `[` from any pane (`]` goes forward), or press Tab until the Log border is highlighted and use the arrows, Page Up and Page Down. Left or Right returns to the lists.

## Running actions

Selecting an action runs it in the background, writes `> name` to the log and `< name finished` when it ends. Whatever it prints goes to the log, and an error is logged as `Error: ...` instead of closing the menu.

- **One at a time.** While an action runs it is marked in the list: a **■** and "(Enter or Esc stops)" if it can be stopped, or **…** if it runs to the end. Choosing anything else says `Busy with '...'. Press Esc to stop it first.`
- **While a sequence plays** (for example one started by a coin), actions that move hardware, the angle screens and Lip-Sync are refused with a message naming the sequence; wait for it to end. Sequence plays, Edit Config and the mouth-track editor still open.
- **Stoppable actions** run until you press Enter on them again or Esc (for example Mouth Flap and the dispenser's Beam Check). Esc on an action that cannot be interrupted says so; it finishes on its own.
- **Esc also silences the audio**, whether or not an action is running.
- The status line under **Sequences** is the play count: plays today, in total, since the last `goblin-speaks stats --mark refill`, and the time of the last one. Plays started from the menu are counted too.
- **Play actions** under **Sequences** run the whole sequence, exactly as an activator would, and obey the [one sequence at a time](configuration.md#sequences) rule.
- **Interactive actions.** A component that only has the older `test()` method gets one **Run test** action. The screen steps aside while it asks its questions in the terminal, then comes back. Ctrl+C or end of input there logs "Stopped.".
- **Screens.** Some actions open a full screen instead of running: Edit Config, Browse Sounds, Edit Mouth Movements, Lip-Sync and the Set Angles screens, described below.

## Actions by component

### Sequences

One **Play *name*** action per sequence in the config.

### audio

| Action | What it does |
|---|---|
| Browse Sounds | Opens the [sound browser](#browse-sounds): pick a bank, then play any sound in it. Only shown when there is at least one bank. |
| Edit Mouth Movements | Opens the [mouth movement screens](#edit-mouth-movements). Only shown when there is at least one bank. |
| Edit Config | Edits the `audio_player` settings. |

### Animatronic body (`gs_body`)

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
| Set Mouth Angles | Opens the [servo angle screen](#set-angles) to find `mouth_closed_angle` and `mouth_open_angle`. |
| Set Arm Angles | The same for the arm, to find `arm_start` and `arm_end`. |
| Lip-Sync | Opens the [sound picker](#lip-sync) and plays the chosen sound with the mouth following it. Only shown when the audio player is loaded. |
| Edit Config | Edits the body's settings. |

The body's settings are described in [Animatronic Body](../components/goblin-speaks-animatronic-body.md).

### Card dispensers

The actions depend on the class.

- **`single_stepper`** has the base dispenser's test: it asks how many items to dispense, then dispenses them.
- **`two_motor_card`** offers [hardware checks](../hardware/two-motor-card-dispenser/calibration.md#first-run):

| Action | What it does |
|---|---|
| Beam Check (until stopped) | Shows the beam sensor live. Stoppable. |
| Pick Motor: Coil Check / Exit Motor: Coil Check | Energises each coil in turn so you can check wiring and direction. |
| Pick Motor: Move Test / Exit Motor: Move Test | Moves that motor a fixed distance forward and back (the distance is in the label). |
| Dispense One Card | A full dispense with the beam, as a sequence would do it. |
| Run Both Motors (until stopped, beam not used) | Runs both motors continuously. Stoppable. |

Each check waits for a card that is being dealt, and turns both motors off when it ends. The status line shows the beam, both motors and the last result.

### Plugins

A plugin offers whatever its `test_actions()` returns, or **Run test** if it only has `test()`. See [the plugin pages](plugins.md) and the [Dispenser Interface](component-classes/dispenser-interface.md#optional-methods-test_actions-status-and-config_fields).

## Edit Config

Every component ends with an **Edit Config** action. It opens a table of that component's settings: the name, the value in use, the default and what it does. Settings you have set in `config.yml` are shown in bold green; the rest show the default. The `audio` entry edits `audio_player`; every other component edits `components.<name>`.

| Key | Does |
|---|---|
| Enter | Edit the highlighted setting. Type numbers, `true`/`false`, lists like `[17, 18, 27, 22]`, or text |
| a | Add a setting that is not listed |
| d | Reset to the default (removes it from the file) |
| s | Save to `/etc/goblin-speaks/config.yml` |
| Esc | Close (press twice to discard unsaved changes) |

- A value is rejected at the prompt if its type does not match the default (a number where a list belongs, for example), or if it is outside the built-in component's range (servo channels, pins, angles, pulse widths and distances). The same checks run when a component loads, so a hand-edited file with, say, `arm_pin: zero` is refused at start-up with the setting named, not later in the middle of a sequence.
- Saving **reloads the components** in the menu straight away (plugins are read from disk again too): a running action is stopped, the pins are released and everything is rebuilt from the new file. If the new settings cannot load (a bad pin, say), the previous file is restored and loaded again, and the log says so. If even that fails, the log says nothing is loaded; quit with `q`, fix the file and start the menu again. While it reloads, actions answer "Reloading the configuration; try again in a moment."
- The background service is a separate process: run `goblin-speaks stop` then `goblin-speaks start` to apply a change there.
- Saving keeps your **comments and layout** and keeps the previous copy as `config.yml.bak`. After a save the log lists anything the config check finds; an error stops the reload, and the previous file is put back. The new file is written beside the old one and renamed over it, so a power cut mid-save cannot leave half a file.
- The package gives the `goblin` account the `/etc/goblin-speaks` folder and its `config.yml`, so the menu can save and keep a backup beside it. On a machine set up before that, a save is refused with a hint: run `sudo chown goblin /etc/goblin-speaks /etc/goblin-speaks/config.yml` once (installing an update does it too), or open the menu with `sudo`.
- All built-in components list every setting with its default. A plugin shows the keys already in your file unless it defines `config_fields()`; add others with `a`. `type` and `class` are not editable here.
- If the config file is not valid YAML, or is not a set of `name: value` settings, the editor does not open and the log says why. A section left blank in the file (`audio_player:` with nothing under it) is filled in when you save.
- Sequences and activators are edited in the file directly.

## Set Angles

Set Mouth Angles and Set Arm Angles open a screen that names the servo and the channel the config expects it on (`mouth_pin` or `arm_pin`), with the angle in large digits, a gauge from 0 to 180 degrees showing where the servo is and the angles you have marked, and a **Controls** box at the bottom listing the keys, each highlighted apart from what it does.

| Key | Does |
|---|---|
| Left / Right | Move 1 degree down / up. |
| Down / Up | Move 10 degrees. |
| `g` | Type an angle and press Enter to go there; Esc cancels the typing. |
| `c` / `o` (mouth) or `s` / `e` (arm) | Mark the current angle as closed / open, or start / end. |
| `t` | Swap between the two marked angles, to check them. |
| Enter | Save the marked angles to the config and close. |
| Esc | Close without saving. If angles are marked, it asks first; Esc again throws them away. |

- The servo is not told an angle until the first move, so it does not jump when you open the screen; the screen says so until then. If the servo cannot be reached, the screen does not open and the log says so.
- Enter writes the marked values under the component in the config the same way Edit Config does (comments kept, previous copy kept as `config.yml.bak`), then reloads the components so the new angles are in use at once. The servo stays where you left it. The log lists what was saved next to the old values.
- Without saving, the log lists the angles you marked ("Not saved"). If the file cannot be written, the log says why and lists the values so you can enter them by hand.
- Take care not to push a servo against its stop, which can strain it; approach each limit in single degrees.

## Browse Sounds

Under **audio**. Opens the same picker as Lip-Sync, with every bank (not only those that make mouth tracks) and, for each sound, its length in seconds. Enter on a bank opens it; Enter on a sound plays it, as an action named **Play: *bank* / *sound*** in the log. The picker stays open above the log, so you can listen to the sounds one after another. The keys are the same as in [Lip-Sync](#lip-sync): Esc stops the sound that is playing, then goes back from a bank to the bank list, then closes; `q` closes. The mouth does not move.

## Lip-Sync

The body's **Lip-Sync** action opens a picker above the log: first the sound banks that make mouth tracks (banks with `mouth_tracks` off are left out, with a hint on how to turn it on if none remain), each with its number of sounds; then the sounds in the one you choose, each marked **track** or **no track (the mouth will flap)**.

| Key | Does |
|---|---|
| Up, Down | Move |
| Enter | On a bank: open it. On a sound: play it, moving the mouth with it. The picker stays open |
| Esc | While a sound plays: stop it. Otherwise, in a bank's sounds: back to the banks; in the banks: close |
| q | Close |

The picker stays open after a sound, and the log underneath stays visible, so you can try one track after another without going back through the menu. Each play runs as an ordinary action named **Lip-Sync: *bank* / *sound***, so it appears in the log. Choosing another sound while one plays says the menu is busy; press Esc to stop it first. Use it to judge the sync and tune `mouth_sync_offset` (close the picker, save the setting and try again).

## Edit Mouth Movements

Under **audio**. Opens a list of every bank, each with whether it is making mouth tracks, and the sounds under it, each marked **track** or **no track**.

| Key | Does |
|---|---|
| Up, Down | Move |
| Enter | On a sound: open the mouth editor for it |
| g | On a bank or one of its sounds: turn making tracks on or off for that bank. Saves `mouth_tracks` for the bank to the config (comments kept, `.bak` kept) and makes any missing tracks straight away; the list is busy until that is done |
| Esc, q | Close |

The mouth editor itself, with its keys, is described under [Editing Mouth Movements](audio-player.md#editing-mouth-movements) in the audio player page. Saving a track there takes effect in the menu at once; the background service needs a restart.

## The mouse and a dropped connection

The menu does not turn on the mouse unless you run `goblin-speaks menu --mouse`. A full-screen program asks your terminal for special modes, such as sending a code for every mouse movement, and switches them off when it exits. If the connection breaks (SSH dropping, a closed laptop), the switch-off never arrives, and the terminal then fills with text like `[<35;129;18M` when you move the mouse. The menu therefore asks for as little as it can (it also asks the terminal not to send focus reports), and it sends the switch-off codes again when it ends.

Nothing can reach a terminal that is already disconnected, so if one does go wrong, type `reset` and press Enter (it works even with the junk on screen), or run:

```bash
printf '\033[?1000l\033[?1003l\033[?1006l\033[?1015l\033[?1004l\033[?2004l'
```

There is no need to close the terminal. `--mouse` turns clicking on, at the price of that risk.

A menu that is told its terminal has closed stops any running test and exits by itself within about 5 seconds. `goblin-speaks stop` clears any that were left behind; see [`stop`](cli.md#stop).
