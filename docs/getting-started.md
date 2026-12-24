---
layout: default
title: Getting Started
description: Set up a Raspberry Pi, write a first config, test it and run it.
---

# Getting Started

This gets a Raspberry Pi running Goblin Speaks with a card dispenser and a coin reader: drop in a coin, get a card.

## 1. Set up the Raspberry Pi

```bash
curl -sL https://raw.githubusercontent.com/gobbolab/goblin-speaks/main/linux/setup.sh | sudo bash
```

This installs the latest release and starts `goblin.service`. See [Raspberry Pi Setup](software/raspberry-pi-setup.md) for what it does.

## 2. Write a minimal config

The first start creates an empty one if there is none. Fill it in from the [web page](software/web-ui.md), or by hand:

```bash
sudo mkdir -p /etc/goblin-speaks
sudo nano /etc/goblin-speaks/config.yml
```

```yaml
config_version: 3

activators:
  coin_reader:
    type: gpiozero_button
    sequence: deal
    trigger_pin: 21

components:
  card_dispenser:
    type: dispenser
    class: single_stepper   # uses GPIO 17, 18, 27 and 22

sequences:
  deal:
    blocks:
      - component: card_dispenser
        action: dispense
```

Wire the [single-motor dispenser](components/goblin-speaks-card-dispenser.md) driver to the [pins listed here](software/component-classes/single-stepper-dispenser.md#gpio-pin-wiring), and the output of the [coin reader](components/goblin-speaks-coin-reader.md) to GPIO 21, sharing a ground with the Pi. Its build guide is not written yet.

The coin reader uses the `gpiozero_button` activator, which turns on the Pi's pull-up and triggers when the pin is **pulled low**. With a bare IR phototransistor (collector to the pin, emitter to ground) the pin goes high while a coin blocks the beam, so the sequence starts as the coin clears it. Do not feed more than 3.3 V into a GPIO pin.

The audio player always loads, so the Pi needs a working audio output.

## 3. Test it

First have the config checked for mistakes, which needs no hardware:

```bash
goblin-speaks check
```

```bash
sudo systemctl stop goblin.service
sudo -u goblin -H goblin-speaks menu
```

The [test screen](software/menu.md) lists your sequences and the tests for each component. Use the arrow keys and Enter, and press `q` to leave.

## 4. Run it

```bash
sudo systemctl start goblin.service
```

Drop a coin through the reader to deal a card. To watch the output, see [Raspberry Pi Setup](software/raspberry-pi-setup.md#accessing-the-application-terminal).

## Next: build a machine

- [Goblin Speaks Example](goblin-speaks-example.md): a full machine config with audio and animation
- [Hardware](components/overview.md): parts you can build
- [Configuration](software/configuration.md): every section of the config file
