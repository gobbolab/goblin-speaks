---
layout: default
title: Configuration
description: How to configure components and play sequences for a Goblin Speaks machine.
---

# Configuration

The Goblin Speaks machine is configured through a single YAML file located at `/etc/goblin-speaks/config.yml`. If there is no file, an empty one is created, with nothing set up; the machine then runs so that you can add things from the web page. If the file exists but is not valid YAML, the machine and the menu refuse to start and name the file and the problem, rather than starting with nothing configured. The config file wires together an audio player, hardware components, activators that trigger sequences, and the sequences themselves.

## Config version and checking

The first line of the file is its format version:

```yaml
config_version: 3
```

A file without it is read as version 0, the format before the number existed, and works unchanged. When a release changes the format, it raises the number and `goblin-speaks migrate` brings your file up to date. Sequences are the exception: since version 3 they are [timelines](#sequences), and a file that still has lists of steps must be rewritten by hand. It keeps your comments, keeps the old file as `config.yml.bak`, and never runs by itself. A file from a newer release than the one installed is refused, with a message to update.

`goblin-speaks check` looks for mistakes without touching any hardware, and the machine runs the same check every time it starts. With any error the machine loads nothing, though its [web page](web-ui.md#when-the-config-is-wrong) still starts so the file can be fixed there; each error is listed with its place in the file; warnings are printed and the machine goes on. It checks:

- the file is valid YAML, and its `config_version` is one this release reads;
- sections and settings are known. A mistyped name such as `trigger_pn` is reported with a suggestion, where it would otherwise be ignored and the default used;
- values have the right type and are within the limits each built-in component loads with;
- every component's `type` and `class` exist, as built-ins or plugins;
- sequences: each block's component, action and argument names and when it starts, and activators naming a sequence that exists;
- no two things use the same GPIO pin, and the arm and mouth do not share a servo channel;
- every sound bank a sequence plays is defined, its folder exists and it has sounds.

See [`check`](cli.md#check) and [`migrate`](cli.md#migrate).

## Audio Player

The sound player is part of the machine rather than a component, so there is nothing to declare for it. Its settings and sound banks are in a top-level `audio_player` section, described on the [Audio Player](audio-player.md#configuration-reference) page, and sequences play sounds with `sound:` steps (see [Sound steps](#sound-steps)). The names `audio` and `sounds` can't be used for components.

## Activators

Activators are components that watch for a trigger condition — a button press, a sensor signal, a coin drop — and fire a named sequence when that condition is met. They are declared in the `activators` section. Each activator is given a name (your choice), a `type`, the `sequence` it should play when triggered, and any type-specific settings.

```yaml
activators:
  push_button:
    type: gpiozero_button
    sequence: fortune
    trigger_pin: 21
```

### Activator Fields

| Field | Required | Description |
|-------|----------|-------------|
| `type` | Yes | The activator implementation to use. |
| `sequence` | Yes | The name of a sequence (defined in `sequences`) to play when this activator fires. |
| *(other keys)* | No | Type-specific settings passed through to the implementation. |

### Activator Types

#### `gpiozero_button`

A GPIO button or digital sensor backed by the [gpiozero](https://gpiozero.readthedocs.io/) library. Compatible with physical buttons, IR beam sensors, reed switches, and any other component that signals via a digital GPIO pin.

| Setting | Default | Description |
|---------|---------|-------------|
| `trigger_pin` | `21` | The BCM GPIO number (0 to 27) to listen on. The input is pulled up, so the sensor or button connects it to ground. |
| `bounce_time` | `0.05` | Seconds after a trigger during which further changes are ignored, so a bouncing switch fires once. `0` turns it off. |

Do not reuse a pin that a component uses: `single_stepper` uses GPIO 17, 18, 27 and 22.

## Components

The `components` section declares every hardware component attached to your machine other than activators. Each component is given a name (your choice) and configured with a `type`, `class`, and any component-specific settings.

```yaml
components:
  goblin_body:
    type: animatronic
    class: gs_body
  card_dispenser:
    type: dispenser
    class: single_stepper
    dispense_steps: 2048
    step_delay: 0.0015
```

### Component Fields

| Field | Required | Description |
|-------|----------|-------------|
| `type` | Yes | The component category. Determines which factory creates it. |
| `class` | Yes | The specific implementation class to instantiate. |
| *(other keys)* | No | Component-specific settings passed through to the implementation. |

### Component Display Name

Every component accepts an optional `display_name` (text). It is the name shown in the menu and web page. Without it the name is tidied: `card_dispenser` is shown as `Card Dispenser`.

```yaml
components:
  card_dispenser:
    display_name: Left Card Dispenser
```

### Component Types

| Type | Description | Available Classes |
|------|-------------|-------------------|
| `animatronic` | Controls animatronic movement and routines | `gs_body` |
| `dispenser` | Controls item/prize dispensing mechanisms | [`single_stepper`](component-classes/single-stepper-dispenser.md), [`two_motor_card`](component-classes/two-motor-card.md) |

### Component Names

The name you give a component (e.g. `goblin_body`, `card_dispenser`) is how you reference it in the `sequences` section. Choose descriptive names that make sense for your build.

## Updates

`goblin-speaks update` installs the latest **stable** release by default. Every push to the main branch is published as a pre-release; a release becomes stable when it is promoted on GitHub (by clearing its pre-release box), after it has been tried on a real machine. A development machine can follow every build instead:

```yaml
update:
  channel: prerelease    # stable (the default) or prerelease
```

| Channel | Installs |
|---|---|
| `stable` | The newest release that is not marked as a pre-release. |
| `prerelease` | The newest release of any kind. |

`update.pin` holds the machine to one release (`pin: v1.2.3`); see [Backups and updates](backup-and-updates.md#releases-going-back-and-pinning).

The update downloads the installer in full before it runs it, and stops if the download fails. The setting is read each time you run `update`. It only chooses what gets installed. The web page's dashboard says whether there is a newer release, and its **Stable** and **Latest** buttons change this setting; the machine never installs one by itself. If there is no stable release yet, the update says so and installs nothing. Any value other than the two above is refused.

## Automatic backups

Off by default. Turn them on to have the machine save a [backup](backup-and-updates.md#automatic-backups) before an `update`, `migrate` or `restore`:

```yaml
backup:
  automatic: true     # false (the default) saves nothing first
  keep: 5             # how many automatic backups to keep (1 to 50)
  sounds: true        # false leaves the sounds out, for a small SD card
```

## Web page

The [web page](web-ui.md) is on by default, on port 8080, with no password. Its settings are all optional:

```yaml
web:
  enabled: true        # false turns it off
  auth: none           # none (the default) or password
  bind: 0.0.0.0        # the address to listen on; 127.0.0.1 is the machine only
  port: 8080
  hosts: []            # extra names the page may be reached by
```

`web.password_hash` is written by `goblin-speaks web-password`; do not type it by hand.

## Sequences

A sequence is what the machine does when it is triggered, written as a timeline: the sounds that play one after another, and blocks that each say when they start. Each key under `sequences` is a name you choose.

```yaml
sequences:
  fortune:
    sounds: [pre_fortune, fortune, post_fortune]
    blocks:
      - component: goblin_body            # the mouth and the arm move for as long as the sounds play
        action: lip_sync
        until: sounds
      - component: goblin_body
        action: move_arm
        until: sounds
      - component: card_dispenser         # starts as the post_fortune sound begins
        action: dispense
        with: post_fortune
```

| Field | Description |
|-------|-------------|
| `sounds` | Played one after another, from the start. Each is a sound bank (`fortune`) or one sound in a bank (`fortune/greeting`). |
| `blocks` | Everything else: component actions, and any further sounds. Their order in the list does not matter. |

The web page's [timeline editor](web-ui.md#setup-and-sequences) reads and writes exactly this, so anything written here by hand can be edited there.

Defining several sequences lets one machine have more than one routine, for example a full `fortune` and a shorter `greeting`, each wired to its own [activator](#activators). The [test menu](menu.md) lists every sequence so you can run each one.

Only one sequence runs at a time, because they share the motors, servos and speaker. A trigger that arrives while a sequence is playing (a coin, or a play from the menu) is ignored and the log says so. A sequence lasts until every block is done and its sounds are over. When the machine is stopped, nothing further starts and waits are cut short.

### Blocks

| Field | Description |
|-------|-------------|
| `component`, `action` | What to do: a component declared in `components`, and one of its [actions](#available-actions). |
| `args` | A map of arguments for the action. |
| `sound` | Instead of `component` and `action`: one more sound (`bank` or `bank/file`), after the others have ended. |
| `name` | A name, so another block can start `after` this one. |

### When a block starts

A block starts at once unless it says otherwise.

| Field | The block starts |
|-------|------------------|
| `wait: 2.5` | 2.5 seconds in. |
| `with: post_fortune` | when that sound in `sounds` starts. |
| `after: pre_fortune` | when that sound is over. |
| `after: sounds` | when all the sounds are over. |
| `after: deal` | when the block named `deal` is done. A list, such as `[deal, sounds]`, waits for all of them. |

`wait` can be added to `with` or `after`, as that many seconds more.

### How long a block runs

An action that takes `audio_data` or `duration` runs for a number of seconds, given as `duration` in its `args`, or until a sound ends:

| Field | The block runs |
|-------|----------------|
| `args: {duration: 3}` | for 3 seconds. |
| `until: fortune` | until that sound in `sounds` is over. The action is given that stretch of the sounds as its `audio_data`. |
| `until: sounds` | until the last sound is over. |

`until` goes with any way of starting, and takes the place of `duration`. A sound that is over before the block starts is an error.

### Lanes: one thing at a time

Each component does one thing at a time, except where it has parts that move separately: the `gs_body` has a mouth lane (`lip_sync`) and an arm lane (`move_arm`, `reset_arm`). All the sounds are one lane. Blocks in the same lane must not be able to overlap, or the sequence is not valid.

Which sound a bank plays and how long a dispense takes are only known as it runs, so a block has to be clear of the others in its lane however that turns out. Sounds are measured: a block may start at a number of seconds that is past the longest the sounds before it can add up to (and `with` a sound, if the shortest of those before it are long enough). An action with no set length, such as `dispense` or `reset_arm`, can only be followed by starting `after` it (by its `name`). A sound that is not part of `sounds` has to be clear of all of those.

Overlaps are checked by the web page, which will not save them. `goblin-speaks check` does not load the sounds and so does not look for them. If sounds added later are long enough to make blocks overlap, the machine still starts, warns in its log, and the later block waits for its lane to be free.

Every block is checked before anything moves. A block that fails does not stop the others, but whatever is `after` it does not run; the error is reported once the rest are done. In messages and the log, blocks are numbered in the order they are listed.

### Available Actions

Each component type exposes different actions you can call from a sequence:

**Animatronic**

| Action | Args | Returns | Description |
|--------|------|---------|-------------|
| `lip_sync` | `audio_data` (from the block's `until`), or `duration` in seconds | — | Move only the mouth: with the words when it runs `until` a sound that has a mouth track ([lip-sync](audio-player.md#lip-sync)), flapping otherwise. The mouth ends closed. |
| `move_arm` | `audio_data` (from the block's `until`), or `duration` in seconds | — | Move only the arm, sweeping back and forth for as long as the audio lasts. It stays wherever the sweep stopped; follow it with `reset_arm`. |
| `reset_arm` | — | — | Move the arm smoothly back to its start angle (`arm_start`), from wherever it is. |

**Dispenser**

| Action | Args | Returns | Description |
|--------|------|---------|-------------|
| `dispense` | `count` (int, optional) | — | Dispense one or more items. Defaults to 1. |

## Full Example

Below is a complete configuration file that sets up a machine with an animatronic body, a card dispenser, a GPIO button that triggers the `fortune` sequence, and the sequences themselves:

```yaml
components:
  goblin_body:
    type: animatronic
    class: gs_body
  card_dispenser:
    type: dispenser
    class: single_stepper
    dispense_steps: 2048
    step_delay: 0.0015

activators:
  fortune_button:
    type: gpiozero_button
    sequence: fortune
    trigger_pin: 21

sequences:
  fortune:
    sounds: [pre_fortune, fortune, post_fortune]
    blocks:
      - {component: goblin_body, action: lip_sync, until: sounds}
      - {component: goblin_body, action: move_arm, until: sounds}
      - {component: card_dispenser, action: dispense, after: sounds}
```
