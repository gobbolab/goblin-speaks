---
layout: default
title: Goblin Speaks Coin Reader
description: The Goblin Speaks Coin Reader. Page coming soon.
---

# Goblin Speaks Coin Reader

!!! info "Status: page coming soon"
    The build guide for this part has not been written yet. See the [Components Overview](overview.md).

## Connecting it

Wire the reader's output to a GPIO pin (21 by default), sharing a ground with the Pi, and declare it as a [`gpiozero_button` activator](../software/configuration.md#gpiozero_button). The activator turns on the Pi's pull-up and triggers when the pin is **pulled low**. With a bare IR phototransistor (collector to the pin, emitter to ground) the pin goes high while a coin blocks the beam, so the sequence starts as the coin clears it. Do not feed more than 3.3 V into a GPIO pin.
