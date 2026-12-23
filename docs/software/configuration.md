---
layout: default
title: Configuration
description: How to configure components and play sequences for a Goblin Speaks machine.
---

# Configuration

The Goblin Speaks machine is configured through a single YAML file located at `/etc/goblin-speaks/config.yml`. If the file exists but is not valid YAML, the machine and the menu refuse to start and name the file and the problem, rather than starting with nothing configured. The config file wires together an audio player, hardware components, activators that trigger sequences, and the sequences themselves.

## Config version and checking

The first line of the file is its format version:

```yaml
config_version: 1
```

A file without it is read as version 0, the format before the number existed, and works unchanged. When a release changes the format, it raises the number and `goblin-speaks migrate` brings your file up to date. It keeps your comments, keeps the old file as `config.yml.bak`, and never runs by itself. A file from a newer release than the one installed is refused, with a message to update.

`goblin-speaks check` looks for mistakes without touching any hardware, and the machine runs the same check every time it starts. Any error stops the start, and each error is listed with its place in the file; warnings are printed and the machine goes on. It checks:

- the file is valid YAML, and its `config_version` is one this release reads;
- sections and settings are known. A mistyped name such as `trigger_pn` is reported with a suggestion, where it would otherwise be ignored and the default used;
- values have the right type and are within the limits each built-in component loads with;
- every component's `type` and `class` exist, as built-ins or plugins;
- sequences: each step's component, action and argument names, `$references` and `delay`, and activators naming a sequence that exists;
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

The update downloads the installer in full before it runs it, and stops if the download fails. The setting is read each time you run `update`. It only chooses what gets installed; the running machine does not check for updates. If there is no stable release yet, the update says so and installs nothing. Any value other than the two above is refused.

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

The `sequences` section defines named sequences of steps that the machine can execute. Each key under `sequences` is a sequence name you choose, mapped to an ordered list of steps. Steps within a sequence run in order from top to bottom.

```yaml
sequences:
  fortune:
    - sound: [pre_fortune, fortune, post_fortune]
      output: audio_data
    - component: goblin_body
      action: animate
      args:
        audio_data: $audio_data
    - component: card_dispenser
      action: dispense
```

Defining multiple named sequences lets a single machine support more than one routine — for example a full `fortune` sequence and a shorter `greeting` sequence — which can be wired up to different [activators](#activators). The [test menu](menu.md) lists every sequence defined in `sequences` so you can run each one individually.

Only one sequence runs at a time, because they share the motors, servos and speaker. A trigger that arrives while a sequence is playing (a coin, or a play from the menu) is ignored and the log says so. When the machine is stopped, a running sequence finishes the step it is in and starts no more (a `delay` is cut short).

### Step Fields

| Field | Required | Description |
|-------|----------|-------------|
| `component` | Yes | The name of a component declared in `components`. |
| `action` | Yes | The method to call on the component. |
| `args` | No | A map of keyword arguments to pass to the action method. |
| `output` | No | A variable name to capture the action's return value for use by later steps. |
| `delay` | No | Seconds to wait before the step starts. A number, a reference such as `$audio_data.starts.post_fortune`, or a list that adds them up, such as `[$audio_data.ends.pre_fortune, 0.5]`. |

A step can instead be a `parallel` group, described under [Running steps at the same time](#running-steps-at-the-same-time), or a sound step:

### Sound steps

| Field | Required | Description |
|-------|----------|-------------|
| `sound` | Yes | A sound bank (`fortune`), one sound in a bank (`fortune/greeting`), or a list of these to play one after another. |
| `block` | No | `true` to wait for the sound to finish before the next step. Default `false`. |
| `output` | No | A variable name for the result: the total length in seconds, with `.starts.<bank>` and `.ends.<bank>` (when each bank's sound begins and ends) and `.mouth`. |
| `delay` | No | Seconds to wait before the step starts. |

```yaml
- sound: [pre_fortune, fortune, post_fortune]
  output: audio_data
```

See [Playing sounds](audio-player.md#playing-sounds).

### Variable References

Steps can pass data to later steps using the `output` field and `$variable` references. When a step declares `output: audio_data`, its return value is stored under the name `audio_data`. Later steps can reference it with `$audio_data` in their `args`. The name is yours to choose.

In the example above:

1. The `sound` step returns the total duration of the queued sounds, along with more (see below), and stores it as `$audio_data`.
2. The `goblin_body.animate` step receives `$audio_data` as its `audio_data` argument, so the animatronic runs for exactly as long as the audio plays.

Variable references work inside lists as well. Every step is checked before a sequence starts anything moving: a `$reference` to an output no earlier step makes is an error, so is a step with no `action`, an argument name the action does not take, or a required argument that is missing, and the steps of a `parallel` group cannot use each other's outputs (they run at the same time, so the order is not fixed). Outputs made inside a group are available to the steps after it.

An output can hold more than one value. A `sound` step returns a result that is the total length in seconds when used as a number, which is what `$audio_data` gives you, and that also has named parts. Add a dot and a name to pick one out: `$audio_data.starts.<bank>` is the second at which that bank's sound begins, `$audio_data.ends.<bank>` the second it is over, and `$audio_data.mouth` is the [lip-sync](audio-player.md#lip-sync) track. A name that does not exist is an error that lists the ones that do.

### Running steps at the same time

Steps normally run one after another. A `parallel` step starts all of the steps listed under it together and finishes when the last one does; the step after the group waits for it.

```yaml
sequences:
  fortune:
    - sound: [pre_fortune, fortune, post_fortune]
      output: audio_data
    - parallel:
        - component: goblin_body            # moves for as long as the sounds play
          action: animate
          args:
            audio_data: $audio_data
        - component: card_dispenser         # starts as the post_fortune sound begins
          action: dispense
          delay: $audio_data.starts.post_fortune
```

- `delay` works on any step, inside a group or not. Use a number for a fixed wait, or a reference to line it up with a sound (pick a different bank to start earlier or later). The dispenser takes a moment to pick and eject, so the card appears a little after it starts; adjust until it lands where you want.
- Every step in the whole sequence is checked before anything runs, so a typo inside a group stops the sequence at the start instead of halfway through.
- If a step in a group fails, the others carry on to the end and the error is then reported, as it would be for a failing step on its own.
- Outputs from before a group can be used by every step in it. Outputs made by steps inside a group are available after the group, not to its siblings.
- Only run steps in parallel that use different hardware. The dispenser, animatronic and audio do not share anything.
- In error messages and the log, steps in a group are numbered like `2.1` and `2.2`.

### Available Actions

Each component type exposes different actions you can call from a sequence:

**Animatronic**

| Action | Args | Returns | Description |
|--------|------|---------|-------------|
| `animate` | `audio_data` (the audio result, or a number of seconds) | — | Run `lip_sync` and `move_arm` together for as long as the audio lasts; the arm ends at its start angle. With the audio result, the `gs_body` moves its mouth with the sound ([lip-sync](audio-player.md#lip-sync)); with a plain number it flaps. `duration` is the old name for the argument and still works. |
| `lip_sync` | `audio_data` (the audio result, or a number of seconds); `during` (optional: a bank or list of banks) | — | Move only the mouth for as long as the audio lasts: with the words when the audio has a mouth track, flapping otherwise. The mouth ends closed. With `during`, it moves only while those banks of the sound step play, and rests between them. |
| `move_arm` | `audio_data` (the audio result, or a number of seconds); `during` (optional: a bank or list of banks) | — | Move only the arm, sweeping back and forth for as long as the audio lasts. It stays wherever the sweep stopped; follow it with `reset_arm`. With `during`, it moves only while those banks play. |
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
    - sound: [pre_fortune, fortune, post_fortune]
      output: audio_data
    - component: goblin_body
      action: animate
      args:
        audio_data: $audio_data
    - component: card_dispenser
      action: dispense
```
