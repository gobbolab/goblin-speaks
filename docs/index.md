---
layout: default
title: Home
description: Goblin Speaks Penny Arcade Framework documentation home.
---

# Goblin Speaks Penny Arcade Framework

**An open source framework for building your own penny arcade amusement machine on Raspberry Pi.**

Whether you're building a fortune teller, an animatronic show, or something else entirely, Goblin Speaks gives you the building blocks to do it.
The project is inspired by vintage penny arcade machines and fortune teller machines.
It gets its name from the first machine built using the framework, the Goblin Speaks fortune teller.

![Gypsy grandma machine](images/gypsy-grandma.jpg)

## What it does

A Goblin Speaks machine puts on a short show each time someone sets it off. In the fortune teller, a player drops in a coin, the goblin greets them and tells a fortune while its mouth and arm move, and a fortune card comes out at the end.

The Goblin Speaks software runs that show on a Raspberry Pi inside the machine. It waits for the trigger, plays the sounds, moves the motors in time with them, and records each play. What the machine is made of and what it does are settings, so you can build a different machine, or change the show, without writing code.

!!! note "You need a machine first"
    The software drives real hardware: motors, sensors and a speaker wired to a Raspberry Pi. Start with what you want to build ([Hardware](components/overview.md)), then [install the software](software/raspberry-pi-setup.md) on the Pi inside it.

## What a machine is made of

- **Activators** start the show: a coin reader, a button or a sensor.
- **Animatronics** bring a character to life: a mouth that follows the speech, an arm.
- **Dispensers** hand the player something to keep: a fortune card or a token.
- **Audio** plays the voice and effects. Sounds are grouped into banks, such as greetings and fortunes, and each bank is played in order or at random.

A **sequence** ties these together. It is a timeline: which sounds play, and when each movement or dispense starts and how long it lasts. An activator names the sequence it starts.

The framework includes an animatronic body and head, and two card dispensers; see [Hardware](components/overview.md) for the build status of each part. For anything it does not provide, you can write a [plugin](software/plugins.md) in Python without changing the framework.

## What the software gives you

The machine serves a [web page](software/web-ui.md) to phones and laptops on the same network, where you can:

- **Set up the machine:** add components and activators, and change their settings.
- **Build sequences on a timeline:** place movements against the sounds, try them out, then save.
- **Manage sounds:** upload them into banks, and adjust how the mouth moves for each one.
- **Test and tune:** run each part by itself and find servo angles.
- **Look after it:** see how many plays it has had, mark when the cards were refilled, make and restore backups, and see when there is a newer release.

The same settings live in one [config file](software/configuration.md), and there is a [command line](software/cli.md) and a keyboard [test menu](software/menu.md) for working over SSH.

## See it in Action

The framework's namesake machine, the Goblin Speaks fortune teller, is a fortune telling cabinet built entirely from the framework's components: a [Goblin Speaks Body](components/goblin-speaks-animatronic-body.md) and [Head](components/goblin-speaks-head.md) animate as the machine speaks, and a [Card Dispenser](components/goblin-speaks-card-dispenser.md) hands the player a fortune card at the end of the show.

[See how the Goblin Speaks machine works](goblin-speaks-example.md)

## Get Involved

- **Complete a machine** — builders who finish a machine using the framework can apply for a [serial number](serial-numbers.md).
- **Design a component** — built your own component for the framework? Open a PR to link it from the [Components Overview](components/overview.md).

[Browse the code on GitHub](https://github.com/gobbolab/goblin-speaks)