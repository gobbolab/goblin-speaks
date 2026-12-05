---
layout: default
title: Getting Started
description: Set up a Raspberry Pi, write a first config, test it and run it.
---

# Getting Started

This gets a Raspberry Pi running Goblin Speaks with one card dispenser and one button.

## 1. Set up the Raspberry Pi

```bash
curl -sL https://raw.githubusercontent.com/gobbolab/goblin-speaks/main/linux/setup.sh | sudo bash
```

This installs the latest release and starts `goblin.service`. See [Raspberry Pi Setup](software/raspberry-pi-setup.md) for what it does.

## 2. Write a minimal config

The installer does not create a config file, so make one:

```bash
sudo mkdir -p /etc/goblin-speaks
sudo nano /etc/goblin-speaks/config.yml
```

```yaml
activators:
  push_button:
    type: gpiozero_button
    sequence: deal
    trigger_pin: 21

components:
  card_dispenser:
    type: dispenser
    class: single_stepper   # uses GPIO 17, 18, 27 and 22

sequences:
  deal:
    - component: card_dispenser
      action: dispense
```

Wire the button between GPIO 21 and ground, and the [single-motor dispenser](components/goblin-speaks-card-dispenser.md) driver to the [pins listed here](software/component-classes/single-stepper-dispenser.md#gpio-pin-wiring). The audio player always loads, so the Pi needs a working audio output.

## 3. Test it

```bash
sudo systemctl stop goblin.service
sudo -u goblin -H goblin-speaks menu
```

The [menu](software/cli.md#menu) lists your sequences and a test for each component. Choose `0` to exit.

## 4. Run it

```bash
sudo systemctl start goblin.service
```

Press the button to run the sequence. To watch the output, see [Raspberry Pi Setup](software/raspberry-pi-setup.md#accessing-the-application-terminal).

## Next: build a machine

- [Goblin Speaks Example](goblin-speaks-example.md): a full machine config with audio and animation
- [Hardware](components/overview.md): parts you can build
- [Configuration](software/configuration.md): every section of the config file
