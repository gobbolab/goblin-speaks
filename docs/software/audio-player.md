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
- It is worked out when the machine starts, from the sound's own samples, so mp3, wav and flac all work. The first start after adding a sound takes extra time, on the order of a second for a 30-second clip on a Pi; the result is saved next to the sound as `name.mouth.json`, a plain list of numbers, and read back from then on. Replacing the sound makes the saved file out of date, and it is worked out again.
- To tune a track by hand, or to make it elsewhere, put a list of numbers from 0 to 1 in `name.mouth.json` (or `name.json`) next to the sound. It is used as long as it is newer than the sound.
- Set `mouth_tracks: false` to skip all of this; `.mouth` is then empty and the body flaps.

The mouth is started when `animate` is called, and the audio takes a few tens of milliseconds to come out of the speaker. If the mouth looks early or late, set `mouth_sync_offset` on the body (see [Animatronic settings](#animatronic-settings)).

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

  # Work out lip-sync mouth movement for each sound at start-up
  mouth_tracks: true
```

### Animatronic settings

The `gs_body` animatronic's `mouth_sync_offset` (default `0`) is the number of seconds the lip-synced mouth lags the sound. Positive values delay the mouth; negative values move it earlier. Set it under the component in `components`.
