---
layout: default
title: Backups and updates
description: Back up a machine, restore it, and move between releases.
---

# Backups and updates

A machine's whole state is four things: the config, the sounds (with their mouth tracks), the plugins you wrote, and the play log. `goblin-speaks backup` puts them in one zip file and `goblin-speaks restore` puts them back, on the same machine or on a new one.

## Back up

```bash
goblin-speaks backup                    # to ~/backups
goblin-speaks backup /media/usb         # to a folder
goblin-speaks backup my-machine.zip --no-sounds
```

The file is named `goblin-speaks-<host>-<date>-<time>.zip` and readable only by you. It holds a manifest with the app version, the config version and a SHA-256 checksum of every file, so a damaged or edited backup is caught before anything is replaced.

Sounds are included unless you pass `--no-sounds`; they can be large. **Copy the file off the machine** (`scp`, a USB stick). A backup on a dead SD card is no backup.

## Restore

```bash
goblin-speaks restore my-machine.zip
goblin-speaks restore my-machine.zip --only config
```

Restore reads the whole file and checks every checksum first. It then shows what would be replaced and asks. It refuses a backup with paths that lead outside the machine's own folders, a config that fails [`check`](cli.md#check), and a config from a newer release than the one installed (update first, then restore).

When you confirm, it:

1. saves the current config, plugins and play log (see below),
2. stops the machine if it is running,
3. unpacks everything to a scratch folder, then replaces each part,
4. offers to start the machine again.

`--only` takes `config`, `sounds`, `plugins` or `data` and can be repeated. Restoring sounds or plugins replaces the whole folder, so one added since the backup is gone. With automatic backups on, the safety backup holds the sounds too, so a restore that replaces them can be undone. With them off, nothing is saved first. Everything is unpacked and checked before anything is replaced, so a backup that fails to unpack changes nothing.

!!! note
    The restore runs as whichever account you use. Run it as `goblin` (`sudo -u goblin goblin-speaks restore ...`) so the restored files belong to the account that runs the machine.

## Automatic backups

Automatic backups are **off by default**. With `backup.automatic: true` (see [configuration](configuration.md#automatic-backups)), the machine saves its config, sounds, plugins and play log to `/var/backups/goblin-speaks/auto-<reason>-<time>.zip` before `update`, `migrate` and `restore`. The newest five are kept (`backup.keep`), and `backup.sounds: false` leaves the sounds out. With them off, a restore says that the current state was not saved first, so make a backup yourself before restoring. These can be restored like any other backup. Sounds make them as big as your sound folder, so five of them can take real space on the SD card; if the folder has less free space than the sounds need, the sounds are left out of that backup, and a line says so.

## Releases, going back and pinning

```bash
goblin-speaks update                    # the newest release of your channel
goblin-speaks update --list             # what can be installed, and what is kept on the machine
goblin-speaks update --version v1.2.3   # a named release, newer or older
goblin-speaks update --previous         # the release installed before this one
```

Named releases are confirmed first (`v1.2.0 -> v1.1.0`), unless you pass `--yes`. The machine keeps the last three downloaded packages in `/var/cache/goblin-speaks`, so `--previous` and `--version` work without a network when the package is there. Each install adds a line to `/var/lib/goblin-speaks/versions.log`; that is how `--previous` knows what was installed.

To hold a machine on one release, for instance one in a venue, **pin** it in the config:

```yaml
update:
  pin: v1.2.3
```

`goblin-speaks update` then installs the pinned release and nothing newer. Use `--version` for a one-off, or remove the pin.

Going back to an older release does not undo config changes: an older release may not understand a config a newer one saved. `goblin-speaks check` tells you, and the backup saved before the update can be restored. There is no automatic rollback after a failed update in this release; the update ends with the installer's error, and `update --previous` or a restore is the way back.
