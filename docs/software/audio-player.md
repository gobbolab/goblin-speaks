---
layout: default
title: Audio Player
description: Details on how the Goblin Speaks Audio Player works.
---

# Audio Player

The [`AudioPlayer`](https://github.com/gobbolab/goblin-speaks/blob/main/src/audio/audio_player.py) class handles all sound playback for the machine. It uses `pygame.mixer` for low-latency audio playback and organizes sounds into user-defined **sound banks**.

## Sound Banks

Sound banks are defined in `config.yml` under `audio_player.sound_banks`. You can create as many banks as you need — there are no predetermined categories. Each bank maps to a subdirectory under the sounds root directory.

```yaml
audio_player:
  sounds_dir: ~/.goblin-speaks/sounds   # optional, this is the default
  sound_banks:
    activation:
      mode: random
    pre_fortune:
      mode: sequential
    fortune:
      mode: sequential
    post_fortune:
      mode: sequential
```

With the config above, the audio player will load sounds from:

- `~/.goblin-speaks/sounds/activation/`
- `~/.goblin-speaks/sounds/pre_fortune/`
- `~/.goblin-speaks/sounds/fortune/`
- `~/.goblin-speaks/sounds/post_fortune/`

### Sounds Directory

The `sounds_dir` key sets the root directory where sound bank subdirectories are located. It defaults to `~/.goblin-speaks/sounds`. Tilde (`~`) is expanded automatically, to the home directory of the user running the software: for the installed service that is `/home/goblin/.goblin-speaks/sounds`.

### Supported Formats

On startup, each bank's directory is scanned for `.mp3`, `.wav` and `.flac` files. Files are loaded in alphabetical order, which determines their sequential playback order.

If a bank's directory does not exist, it is created automatically and the bank is initialized with no sounds. This ensures the expected directory structure is always in place, ready for sound files to be added.

## Playback Modes

Each sound bank has an independent playback mode which is used when a specific filename is not provided for play:

- **`sequential`** *(default)*: Plays the next sound in sequential order, cycling back to the first after the last. This ensures every sound gets equal play.
- **`random`**: A sound is chosen at random each time.

## Playing Sounds

Sound playback is controlled through the `audio` component in your [sequences](configuration.md#sequences). The built-in `audio` component is always available — you don't need to declare it in `components`.

### By Bank (Next Sound)

The `play` action selects the next sound from a bank based on its playback mode.

```yaml
- component: audio
  action: play
  args:
    bank_name: fortune
```

### By Filename

You can play a specific sound by name. The `file_name` can be the full filename (e.g. `greeting.wav`) or just the stem (e.g. `greeting`).

```yaml
- component: audio
  action: play
  args:
    bank_name: activation
    file_name: greeting
```

### Sound Sequences

The `play_sequence` action plays one sound from each of the specified banks in order.
This is useful for chaining sounds from different banks together to make full phrases or effects.

```yaml
- component: audio
  action: play_sequence
  args:
    sound_types: [pre_fortune, fortune, post_fortune]
```

Unknown bank names in the sequence are skipped with a warning. Banks with no loaded sounds are also skipped silently.

### Blocking Playback

Both `play` and `play_sequence` are **non-blocking by default** — they return immediately while audio plays in the background. Set `block: true` to wait for playback to finish before returning.

```yaml
- component: audio
  action: play
  args:
    bank_name: activation
    block: true

- component: audio
  action: play_sequence
  args:
    sound_types: [pre_fortune, fortune, post_fortune]
    block: true
```

### Capturing the Audio Data

Both actions return the total duration of the played audio in seconds, and `play_sequence` returns more than that (see the next section). Use `output` to capture the result for later steps — for example, to run an animation for exactly as long as the audio plays:

```yaml
- component: audio
  action: play_sequence
  args:
    sound_types: [pre_fortune, fortune, post_fortune]
  output: audio_data
- component: goblin_body
  action: animate
  args:
    audio_data: $audio_data
```

### Knowing When Each Sound Starts

`play_sequence` also records the second each bank's sound begins at, so another step can be timed to one of them. Reference it as `$audio_data.starts.<bank>`, or whatever name you gave `output`. This starts the dispenser as the `post_fortune` sound begins, while the animatronic runs for the whole thing (see [running steps at the same time](configuration.md#running-steps-at-the-same-time)):

```yaml
- component: audio
  action: play_sequence
  args:
    sound_types: [pre_fortune, fortune, post_fortune]
  output: audio_data
- parallel:
    - component: goblin_body
      action: animate
      args:
        audio_data: $audio_data
    - component: card_dispenser
      action: dispense
      delay: $audio_data.starts.post_fortune
```

A bank that was skipped (unknown, or with no sounds) has no start time and the reference is an error. If a bank is listed twice, its first sound is the one reported.

### Lip-Sync

Both actions also return a **mouth track**, `$audio_data.mouth`: how far open the mouth should be, from 0 to 1, every 0.05 seconds, for the whole run of sounds. Pass the result straight to an animatronic's `animate` and a body that supports it moves its mouth with the sound instead of flapping. The `gs_body` does:

```yaml
- component: goblin_body
  action: animate
  args:
    audio_data: $audio_data       # a number of seconds here flaps instead
```

How a track is made:

- Each sound is split into 50 ms pieces and the loudness (RMS) of each is measured. The loudness at the 95th percentile of the sound is taken as fully open and the rest scaled to it, so quiet recordings still open the mouth fully. Anything under 15% is held shut.
- It is worked out when the machine starts, for the [banks that make tracks](#choosing-which-banks-make-tracks), from the sound's own samples, so mp3, wav and flac all work. The first start after adding a sound takes extra time (about 0.05 s for a 30-second clip on a laptop, so expect a few times that on a Pi, not measured there); the result is saved next to the sound as `name.mouth.json`, a plain list of numbers, and read back from then on. Replacing the sound makes the saved file out of date, and it is worked out again; the old file is kept as `name.mouth.json.bak`.
- To tune a track by hand, use the [mouth editor](#editing-mouth-movements). To make it elsewhere, put a list of numbers from 0 to 1 in `name.mouth.json` (or `name.json`) next to the sound. It is used as long as it is newer than the sound.

The mouth is started when `animate` is called, and the audio takes a few tens of milliseconds to come out of the speaker. If the mouth looks early or late, set `mouth_sync_offset` on the body (see [Animatronic settings](#animatronic-settings)).

### Choosing Which Banks Make Tracks

`mouth_tracks` can be set on each bank. A bank without its own setting follows `audio_player.mouth_tracks`, which is `true` by default.

```yaml
audio_player:
  mouth_tracks: false        # the default for banks
  sound_banks:
    fortune:
      mouth_tracks: true     # speech: make tracks
    sound_effects:
      mode: random           # follows the default: none are made
```

This controls only whether new tracks are **made**. A track already saved next to a sound, including one you made in the editor, is still used; delete the file to stop using it. Where a sound has no track, the mouth stays shut if other sounds in the same `play_sequence` have one. If none of them has one, the body flaps.

You can also switch this from the test menu: **audio**, **Edit Mouth Movements**, highlight a bank or one of its sounds and press `g`. That saves the setting to the config file (without its comments, keeping a `.bak` copy, the same as Edit Config) and makes any missing tracks straight away.

### Editing Mouth Movements

In [`goblin-speaks menu`](cli.md#menu), choose **audio**, then **Edit Mouth Movements**, then a sound. The screen shows a mouth opened as far as the track says at the current moment, with the percentage and the servo angle that works out to. Under it, a graph shows the whole track a column per 0.05 seconds, with how loud the sound is beneath for reference.

| Key | Does |
|---|---|
| Space | Play or pause |
| r, Home | Rewind to the start |
| Left / Right | Move one step (0.05 s) |
| [ / ], Page Up / Page Down | Move one second |
| End | Go to the end |
| Up / Down | Open or close the mouth by 10% |
| 0 to 9, f | Set the mouth to 0% to 90%, or fully open |
| v | Start selecting; move to the other end and every change applies to all of it. Press again to stop |
| u | Undo |
| g | Replace the whole track with one worked out from the sound's loudness |
| s | Save to `name.mouth.json` |
| Esc, q | Close. With unsaved changes, press twice to discard them |

Changing the mouth while the sound is playing pauses it first, so the change lands on the moment shown. Saving keeps the previous file as `name.mouth.json.bak`. The menu uses the new track at once; the background service needs `goblin-speaks stop` then `goblin-speaks start`.

The editor moves only the mouth on screen, not the servo. To watch the real mouth, save and use the body's **Lip-Sync** test, where you pick a bank and then the sound to play.

Saving writes next to the sound, so run the menu as a user who can write to the sounds folder, normally `goblin`.

## Configuration Reference

All keys are optional. The defaults shown below are used if a key is absent.

```yaml
audio_player:
  # Root directory for sound bank subdirectories
  sounds_dir: ~/.goblin-speaks/sounds

  # Each key under sound_banks defines a bank
  # Directory is always sounds_dir/bank_name
  sound_banks:
    my_bank:
      mode: sequential    # sequential | random
      mouth_tracks: true  # optional; make lip-sync tracks for this bank

  # Make lip-sync tracks for banks that do not say
  mouth_tracks: true
```

### Animatronic settings

The `gs_body` animatronic's `mouth_sync_offset` (default `0`) is the number of seconds the lip-synced mouth lags the sound. Positive values delay the mouth; negative values move it earlier. Set it under the component in `components`.
