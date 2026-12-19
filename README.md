# Goblin Speaks

An open source framework for building penny arcade style amusement machines on a Raspberry Pi. 
It is named for the first machine built with it, the Goblin Speaks fortune teller.

![A fortune teller machine](docs/images/gypsy-grandma.jpg)

A machine is put together from a few kinds of components, each behind a common interface so that they can be mixed, matched or replaced:

- **Activators** start the show: a coin reader, a button, a sensor.
- **Animatronics** move: a mouth that lip-syncs to the sound, an arm, a head.
- **Dispensers** hand over the prize: a fortune card, a token.
- **Audio** plays narration and effects in banks, picked in order or at random.

**The framework is designed around plugins.** The built-in components, such as the card dispensers and the animatronic body, are a starting point: most machines need a part nobody else has. To add one, write a small Python class for the component type (activator, animatronic or dispenser), drop the file in the plugins folder, and name it in the config. There is no need to touch or fork the framework. A plugin appears in the test menu alongside the built-in components. See [Plugins](https://gobbolab.github.io/goblin-speaks/software/plugins/).

One YAML file declares the components and the sequences they run when an activator fires. Steps can run side by side, wait, and pass results to later steps:

```yaml
sequences:
  fortune:
    - component: audio
      action: play_sequence
      args: {sound_types: [pre_fortune, fortune, post_fortune]}
      output: audio_data
    - parallel:
        - component: goblin_body
          action: animate
          args: {audio_data: $audio_data}
        - component: card_dispenser
          action: dispense
          delay: $audio_data.starts.post_fortune
```

Built in: a full-screen test menu for every component, with servo angle finding and a lip-sync editor, and stable and prerelease update channels.

## Documentation

**https://gobbolab.github.io/goblin-speaks/**

[Getting started](https://gobbolab.github.io/goblin-speaks/getting-started/) · [Configuration](https://gobbolab.github.io/goblin-speaks/software/configuration/) · [Components and hardware](https://gobbolab.github.io/goblin-speaks/components/overview/) · [The Goblin Speaks machine](https://gobbolab.github.io/goblin-speaks/goblin-speaks-example/)

## Install

On a Raspberry Pi:

```bash
curl -sL https://raw.githubusercontent.com/gobbolab/goblin-speaks/main/linux/setup.sh | sudo bash
```

Then write `/etc/goblin-speaks/config.yml` (a [sample](examples/sample-config.yml) is included) and try it with `goblin-speaks menu`.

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
