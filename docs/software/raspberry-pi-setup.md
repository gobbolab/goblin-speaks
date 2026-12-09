---
layout: default
title: Raspberry Pi Setup
description: Details on how to setup your Raspberry Pi to run Goblin Speaks.
---

# Raspberry Pi Setup

The software is designed to run on Raspberry Pi. A setup script is provided in the `linux/` directory which automates the installation and configuration process.

## Running the Setup Script

Execute this command on your Raspberry Pi:

```bash
curl -sL https://raw.githubusercontent.com/gobbolab/goblin-speaks/main/linux/setup.sh | sudo bash
```

## What the Setup Script Does

The [`setup.sh`](https://github.com/gobbolab/goblin-speaks/blob/main/linux/setup.sh) script downloads the newest stable `.deb` release and installs it with `apt`. The package then:

1. Installs `tmux`, a dependency used to keep the application in a persistent session
2. Creates a `goblin` user to run the application, if it does not exist
3. Creates `/home/goblin/goblin-speaks` containing [`launcher.sh`](https://github.com/gobbolab/goblin-speaks/blob/main/linux/launcher.sh)
4. Installs the application in `/opt/goblin-speaks` and links it to `/usr/local/bin/goblin-speaks`
5. Installs, enables and starts [`goblin.service`](https://github.com/gobbolab/goblin-speaks/blob/main/linux/goblin.service)

It does not create `/etc/goblin-speaks/config.yml`; see [Getting Started](../getting-started.md).

To install a pre-release on a new machine, which has no config file yet to say so, name the channel when running the script:

```bash
curl -sL https://raw.githubusercontent.com/gobbolab/goblin-speaks/main/linux/setup.sh | sudo GOBLIN_CHANNEL=prerelease bash
```

## The Launcher Script

The service runs [`launcher.sh`](https://github.com/gobbolab/goblin-speaks/blob/main/linux/launcher.sh), which starts the application with the `run` command. It does not check for updates.

## Updating

Updates are manual. From an account with `sudo` rights, run:

```bash
goblin-speaks update
```

This installs the newest release of your [update channel](configuration.md#updates), which is stable unless you change it, and restarts the service. See [`update`](cli.md#update).

## The Systemd Service

The [`goblin.service`](https://github.com/gobbolab/goblin-speaks/blob/main/linux/goblin.service) file configures systemd to:

- Start the application automatically when the Raspberry Pi boots
- Run the application as the `goblin` user in a tmux session named `goblin`
- Properly clean up the tmux session when the service stops

## Using the Application

Once the setup script completes, `goblin-speaks` is available as a command-line tool. The [CLI](cli.md) page describes every command, including the [test menu](cli.md#menu).

Sounds are loaded from the [sounds directory](audio-player.md#sounds-directory), by default `/home/goblin/.goblin-speaks/sounds` for the service.

### Accessing the Application Terminal

By default, the application runs in a tmux session. To attach to the session and interact with it:

```bash
sudo -u goblin tmux a
```

To detach from the session without stopping it, press `Ctrl+B` followed by `D`.

### Checking Service Status

To view the current status of the Goblin Speaks systemd service:

```bash
systemctl status goblin.service
```

The application's own output goes to its tmux window, not the system journal. To watch it, attach to the session as described above. The journal only records the service starting and stopping:

```bash
sudo journalctl -u goblin.service -f
```

The `-f` flag will follow the log in real-time.

### Restarting the Service

If you need to restart the application:

```bash
sudo systemctl restart goblin.service
```
