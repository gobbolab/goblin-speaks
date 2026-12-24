---
layout: default
title: Raspberry Pi Setup
description: Details on how to setup your Raspberry Pi to run Goblin Speaks.
---

# Raspberry Pi Setup

This installs the software on the Raspberry Pi inside a [machine you have built](../components/overview.md). The machine needs a working audio output, since the audio player always loads. A setup script automates the installation.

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

The first start creates an empty `/etc/goblin-speaks/config.yml` if there is none. Add your components, activators and sequences from the [web page](web-ui.md), or write them into the [config file](configuration.md).

To install a pre-release on a new machine, which has no config file yet to say so, name the channel when running the script:

```bash
curl -sL https://raw.githubusercontent.com/gobbolab/goblin-speaks/main/linux/setup.sh | sudo GOBLIN_CHANNEL=prerelease bash
```

## The Launcher Script

The service runs [`launcher.sh`](https://github.com/gobbolab/goblin-speaks/blob/main/linux/launcher.sh), which starts the application with the `run` command. It does not check for updates.

### Crash recovery

If the application crashes, the launcher starts it again, waiting 2, 5, 10 and then 30 seconds between tries. A run that lasts five minutes counts as healthy and resets the count. After five crashes in a row it gives up and leaves the reason on the screen of the tmux session (`tmux a` as `goblin`). Everything it prints is also written to a log file that outlives the session: read it with [`goblin-speaks logs`](cli.md#logs).

The launcher decides from the exit code of `goblin-speaks run`:

| Exit code | Meaning | Launcher |
| --- | --- | --- |
| 0 | Stopped on purpose (`goblin-speaks stop`, a signal) | Ends |
| 1 | A problem a restart cannot fix: a config error, pins already in use, no activators | Ends, showing the reason |
| 70 or any other | A crash | Starts it again |

## The web page and the data folders

Once the machine runs, its log prints `Web page: http://<address>:8080`. See [Web page](web-ui.md) for what it does, and for the warning that it has no password until you set one.

The installer creates three folders: `/var/lib/goblin-speaks` (the play log and the install history) and `/var/backups/goblin-speaks` (the automatic backups made before an update, migrate or restore), both owned by `goblin`, and `/var/cache/goblin-speaks` (the last three installed packages), owned by root so that the `goblin` account cannot swap a package that root later installs. See [Backups and updates](backup-and-updates.md).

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

Once the setup script completes, `goblin-speaks` is available as a command-line tool. The [CLI](cli.md) page describes every command, including the [test menu](menu.md).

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
