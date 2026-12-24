---
layout: default
title: Web page
description: Control and set up the machine from a browser on the local network.
---

# Web page

While the machine runs, it also serves a web page on port 8080. Open `http://<the machine's address>:8080` from a phone or laptop on the same network. The address is printed in the log when the machine starts (`Web page: http://192.168.1.50:8080 ...`), and `http://<hostname>.local:8080` usually works too.

The page does what the [menu](menu.md) does, without an SSH session, plus the play counts and backups, and it says when there is a newer release.


The sidebar lists the same things as the menu, plus the tools. On a phone it folds away behind the ☰ button. A red **Stop** button is always at the top, whichever page you are on.

| Page | What it does |
| --- | --- |
| **Dashboard** | Play a sequence with one tap, see the play counts (today, 7 days, total, since the last refill), **Mark refill**, and jump to any component with its live status. **+ New sequence**, **+ Add component** and **+ Add activator** are here, as is editing and removing activators. |
| **Each component** (card dispenser, animatronic body, …) | Its status, its test actions with **Run** and **Stop**, **Adjust…** for servo angles (a slider, step buttons and mark buttons), and its settings as a form with changed values highlighted. **Save and reload** keeps your comments. |
| **Sound Manager** | The sound player, which is part of the machine rather than a component: its **Settings** (the sounds folder, mouth tracks), and the banks as tabs, with **+ New bank**, **Rename** and **Remove** for the one shown. Renaming also renames its folder and updates the sequences that play it; removing is refused while a sequence still plays the bank, and asks whether to delete its sound files too (they are kept by default). Each change saves the config (keeping your comments) and reloads the machine. For each sound: play, lip-sync, download, delete (with its saved mouth track; refused while a sequence plays that exact sound by name), upload new ones (**Upload sounds…** opens a file picker; choose one or many, and they upload as soon as you confirm), and **Edit mouth** for its mouth track (see [below](#mouth-editor)). |
| **Config file** | The whole config as text. **Check** lists the problems; **Save and reload** writes exactly the text (keeping the old file as `config.yml.bak`) and reloads the machine. A config with errors is not saved. |
| **Backups** | Make a [backup](backup-and-updates.md), download it, restore one from the machine, or **Restore from a backup file…** to pick one from your computer (it is read as soon as you choose it, and you confirm what to restore before anything changes). |

Actions are listed by short names (`Beam Check`, not its longer description); ones that keep going show *until stopped*. Components are shown by a friendly name: `card_dispenser` becomes **Card Dispenser**. To use your own (for example to tell two card dispensers apart), set `display_name` on the component, either in its **Settings** or in the config. The same name is used in the menu.

The log at the bottom third of every page is the machine's own output, live; it can be made taller or hidden. Action and settings lists scroll on their own, so the log is always in view. Test actions that need a keyboard (the ones the menu shows as "Run test") are not available on the page.

The page is a client of a JSON API that scripts can use too; see the [Web API](api.md).

### When the config is wrong

A mistake in the config does not keep the page from starting. The machine comes up with **nothing loaded** (no sounds, components or activators, so nothing can be triggered), and a red bar says what is wrong. Fix it on the **Config** page; saving it loads the machine, with no restart. A fix made another way, such as over SSH, needs a restart.

The page stays off if it cannot tell how you want it protected: the `web` settings themselves are broken, or a file that cannot be read mentions a password. `goblin-speaks check` finds the mistake.

### Mouth editor

A face moves its mouth with the track while the sound plays. The sound plays in your browser, not on the machine, so you can pause and step through it exactly.

* **Moving around:** play and pause, back and forward 1 s, 0.5 s or one bar (0.05 s), or click or drag on the time bar above the bars (it shows the time you are pointing at). Space plays and pauses; the arrow keys move 0.5 s, or 1 s with Shift.
* **Changing the mouth:** drag the face down to open it or up to close it at the moment shown (**Drag changes** sets how much of the sound that covers), or drag across the bars. **Undo** takes back one drag at a time.
* **Save** keeps the track. To try it on the goblin itself, use **Lip-sync** on the sound.

## Passwords and the network

!!! warning
    **By default the page has no password**, and it is open to everything on the network the machine is connected to. Anyone there can run the motors, change the config, or restore a backup. That suits a machine on your own bench network; it does not suit a venue's shared Wi-Fi. A banner on the page says so while there is no password.

To require a password:

```bash
goblin-speaks web-password      # asks twice, saves a hash in the config
```

```yaml
web:
  auth: password
```

then restart the machine. There is one password, shared by everyone. Wrong guesses are limited to 5 a minute from each address. A login lasts 12 hours and ends when the machine restarts. The password is stored as a scrypt hash, never as text. The page is plain HTTP, so on a network you do not trust, a password can be read by others on it; use [Tailscale](https://tailscale.com/) (below) or leave the page off.

Restoring a backup from the page includes the `plugins` part only when a password is set: plugins are code that the machine runs, so without a password anyone on the network could send some. Without a password, restore plugins with `goblin-speaks restore` in a terminal. A backup that is uploaded but not confirmed within 10 minutes is forgotten.

Whatever the password setting, the page:

- refuses requests whose `Host` is not an IP address, `localhost`, `*.local` or the machine's own name (a defence against DNS rebinding). If you reach the machine by another name, list it in `web.hosts`;
- refuses a change that comes from another web page (it checks `Origin` and needs a header only this page sends);
- writes each change (a saved config, a restore, an update, a backup) to the log with the address it came from.

### Reaching it from elsewhere

Do not open the port on your router. Install [Tailscale](https://tailscale.com/kb/1031/install-a-linux-client) on the Pi and on your laptop or phone; the machine then has a private address that works from anywhere, and nobody else can reach it. Add that name to `web.hosts` if the page refuses it.

## Components, activators and sequences

The menu lists every component and every sequence, then the tools: **Backup**, **Config** and **Sound Manager**. New components, activators and sequences are added from the dashboard; a component’s own page duplicates, renames or removes it; a sequence opens in its timeline editor. None of this needs the config file to be edited by hand.

* **Adding a component:** choose its kind and class, name it and fill in its settings. Settings left alone use their defaults. A pin another part already uses is refused, with the reason.
* **Copying the config:** the **Config** page has **Copy to clipboard**.
* **Editing a sequence:** a sequence opens as a **timeline**, with the sounds on a pinned lane at the top and the components under it. A component can have several lanes: the goblin body has a Mouth lane and an Arm lane, so the mouth can move while the arm is held still. Click a block to change it. Each lane has a **+ Block** button that adds a block after what is already there. Blocks in one lane cannot overlap: a change that would make them is undone, and a message says which block is in the way. The check uses the longest file in each bank, so a block may start at a number of seconds that is past them. A block's left edge is exactly when it starts and its width is how long it lasts, so short ones are narrow. Each block is named below its lane, with a line up to it; where blocks are crowded the names step down so that none covers another. Click a block or its name to select it. An action that knows roughly how long it takes, such as dealing a card, is drawn solid for the fastest case and hatched up to the slowest, worked out from the component's settings. Anything else with no known length is a small marker. Use **−**, **Fit** and **+** to zoom.
    * **Sounds:** each bank in the `sounds` list is its own box in the Sounds lane, laid end to end. A box's solid part is the shortest sound in the bank and the hatched part is how much longer another pick could run. The seconds ruler is the *latest possible* time, since sounds are picked at random. **+ Block** adds the next of these; a bank that is already there is added as a further sound after them instead.
    * **When a block starts:** at a number of seconds, when a sound starts or ends, when all the sounds end, or when another block ends, each with an optional extra number of seconds (or drag the block sideways).
    * **How long a block runs:** **Runs for** is **Seconds** (type the number, or drag the block's grip) or **Duration of Sound** (choose the sound it ends with).
* The timeline is the only view, and shows every sequence exactly as the [config file](configuration.md#sequences) holds it. A problem is listed above it and outlined in red; click it to open the block. **YAML** shows the text, for copying a sequence or pasting one in, and the button becomes **Timeline** to go back. What you type is taken up when you go back, run or save. **Run** tries the sequence without saving it, **Stop** ends it, and **Save and reload** writes the config.
* Saving checks everything first and keeps the previous file as a `.bak`. The page warns before you leave with unsaved changes.

Not available yet: continuing past a step that fails, and reordering the banks of a sound sequence in place (remove one and add it again).

## Settings

```yaml
web:
  enabled: true        # false: no web page
  title: Lobby goblin  # the name of this machine, shown under "Goblin Speaks" and in the browser tab
  auth: none           # none or password
  bind: 0.0.0.0        # 127.0.0.1 to listen only on the machine itself
  port: 8080
  hosts: []            # extra names the page may be reached by
  # password_hash: set by goblin-speaks web-password
```

If the port is taken, or `auth` is `password` with no password set, the page does not start. The machine itself runs on, and says why in its log.

## Version

The dashboard says whether the installed version is the newest of the chosen channel, or that a newer one is available. **Stable** and **Latest** choose the channel; it is saved as [`update.channel`](configuration.md#updates) (`stable` or `prerelease`) without restarting anything. **Check again** asks GitHub now; otherwise the answer is remembered for 15 minutes.

The page does not install anything. Run `goblin-speaks update` in a terminal on the machine.
