# Goblin Speaks

An open source framework for building penny arcade style amusement machines on a Raspberry Pi. 
It is named for the first machine built with it, the Goblin Speaks fortune teller.

![A fortune teller machine](docs/images/gypsy-grandma.jpg)

A machine is put together from a few kinds of components, each behind a common interface so that they can be mixed, matched or replaced:

- **Activators** start the show: a coin reader, a button, a sensor.
- **Animatronics** move: a mouth that lip-syncs to the sound, an arm, a head.
- **Dispensers** hand over the prize: a fortune card, a token.
- **Audio** plays narration and effects in banks, picked in order or at random.

The framework is modular all the way down: the built-in components are a starting point, and your own can be added as [plugins](https://gobbolab.github.io/goblin-speaks/software/plugins/), without changing the framework itself.

One YAML file declares the components and the sequences they run when an activator fires. A sequence is a timeline: its sounds, and blocks that each say when they start:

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

The running machine serves a web page for setting it up from a phone or laptop: components and activators, a timeline editor for sequences, sounds and mouth movements, backups and play counts. There is also a command line and a full-screen test menu for working over SSH.

## Documentation

**https://gobbolab.github.io/goblin-speaks/**

[Overview](https://gobbolab.github.io/goblin-speaks/) · [Configuration](https://gobbolab.github.io/goblin-speaks/software/configuration/) · [Components and hardware](https://gobbolab.github.io/goblin-speaks/components/overview/) · [The Goblin Speaks machine](https://gobbolab.github.io/goblin-speaks/goblin-speaks-example/)

## Install

The software drives real hardware, so [build a machine](https://gobbolab.github.io/goblin-speaks/components/overview/) first. Then see [Raspberry Pi Setup](https://gobbolab.github.io/goblin-speaks/software/raspberry-pi-setup/) to install it on the Pi inside.

## Repository

| Path | Contents |
|---|---|
| `src/` | The application |
| `examples/` | Sample config |
| `linux/` | Installer, launcher, systemd service, Debian packaging |
| `docs/`, `mkdocs.yml` | The documentation site |
| `tests/` | Tests, which run without Pi hardware |

Run the tests with `pip install -r requirements-dev.txt gpiozero pyyaml typer textual pygame && python -m pytest`, and preview the docs with `pip install -r requirements.txt && mkdocs serve`.

## License

[MIT](LICENSE)
