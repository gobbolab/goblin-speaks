# goblin-speaks

An open source framework for building penny arcade style amusement machines on Raspberry Pi. A YAML config file declares your machine's activators, animatronics, dispensers and audio, and the sequence to run when a player triggers it.

**Documentation:** https://gobbolab.github.io/goblin-speaks/

## Quick start

On a Raspberry Pi:

```bash
curl -sL https://raw.githubusercontent.com/gobbolab/goblin-speaks/main/linux/setup.sh | sudo bash
```

Then write `/etc/goblin-speaks/config.yml` and test it with `sudo -u goblin -H goblin-speaks menu`. See [Getting Started](https://gobbolab.github.io/goblin-speaks/getting-started/).

## Repository layout

| Path | Contents |
|---|---|
| `src/` | The application |
| `examples/` | Sample config |
| `linux/` | Setup script, launcher, systemd service, Debian packaging |
| `docs/`, `mkdocs.yml` | Documentation site |
| `tests/` | Tests that run without Pi hardware |

## Development

Tests: `pip install pytest pytest-asyncio gpiozero pyyaml typer textual && python -m pytest tests`

Docs: `pip install -r requirements.txt && mkdocs serve`
