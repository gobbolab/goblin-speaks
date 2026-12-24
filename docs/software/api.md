# Web API

The [web page](web-ui.md) is a thin client over a JSON API served by the same process on the same port (8080). Everything the page does goes through the endpoints below, so a script, Home Assistant, or a button box can do the same.

!!! warning "Status of this API"
    This is the page's own API, documented as it is. It is not versioned, and it can change between releases when the page changes. Actions are addressed by **name and position in a list**, so adding an action to a component can shift the numbers: always read `GET /api/state` first and find the action by its `label`. There is no API token yet; see [Authentication](#authentication).

## Conventions

| | |
| --- | --- |
| Base URL | `http://<machine>:8080/api/` |
| Format | JSON in, JSON out (`Content-Type` is not checked on requests). A few endpoints return files or a stream, noted below. |
| Errors | A non-2xx status and `{"error": "A sentence you can show a person."}`. |
| Size limits | JSON bodies up to 2 MB. Sound uploads up to 60 MB. |
| Caching | Every response is `Cache-Control: no-store`. |

### Required on every request

- **`Host`** must be an IP address, `localhost`, `*.local`, the machine's own name, or a name listed in `web.hosts`. Anything else gets `403` (a defence against DNS rebinding). Connecting by IP address always works.
- **Changing requests** (`POST` and `PUT`) must also send the header `X-Goblin: 1`. If an `Origin` header is present, it must match `Host`. Without the custom header the answer is `403 "The request did not come from this page."`. `GET` needs neither.

### Status codes

| Code | Meaning |
| --- | --- |
| 200 | Done. |
| 400 | The request was wrong (bad value, unknown name in the body, invalid config, and so on). |
| 401 | Password mode, and no valid session. |
| 403 | Host, `Origin` or `X-Goblin` check failed, or plugins can't be restored without a password. |
| 404 | No such endpoint, component, action, bank, sound or staged backup. |
| 409 | Busy or conflicting: something else is running, the components are reloading, another change is being applied, or the config file changed since you read it. Try again shortly. |
| 413 | Request too large. |
| 429 | Too many wrong passwords. |
| 500 | The machine failed to do it (a servo that can't be reached, a config that didn't load, ...). |
| 502 | The release list couldn't be fetched from GitHub. |

## Authentication

With the default `web.auth: none` there is nothing to do. Anyone who can reach the port can call everything.

With `web.auth: password`:

```bash
# log in; the answer sets the cookie goblin_session (12 hours, HttpOnly)
curl -c jar -H 'X-Goblin: 1' -d '{"password":"…"}' http://goblin.local:8080/api/login
# then send the cookie on every call
curl -b jar http://goblin.local:8080/api/state
```

Wrong guesses are limited to 5 a minute per address (`429`). Sessions end after 12 hours or when the machine restarts (`401`: log in again).

### `GET /api/session`
Who and what this is. Works without logging in; before login in password mode it reveals only `version`, `auth` and `logged_in`.

```json
{"version": "0.0.132", "host": "goblin-pi", "addresses": ["192.168.1.50"], "port": 8080,
 "auth": "none", "logged_in": true, "banner": "Anyone on this network can open this page. …"}
```

### `POST /api/login`
Body `{"password": "…"}`. `200 {"ok": true}` and the cookie, `401` for a wrong password, `429` when throttled. With `auth: none` it just answers `{"ok": true}`.

### `POST /api/logout`
Ends the session and clears the cookie. `{"ok": true}`.

## State and actions

### `GET /api/state`
Everything the page draws: what is running and every component with its actions.

```json
{
  "busy": null,
  "playing": null,
  "reloading": false,
  "status": "",
  "entries": [
    {"name": "Sequences", "title": "Sequences", "status": "",
     "actions": [{"label": "Play greet", "kind": "sequence", "stoppable": false}]},
    {"name": "card_dispenser", "title": "Card Dispenser",
     "status": "beam BLOCKED   pick idle   exit idle   last result: -",
     "actions": [
       {"label": "Beam Check (until stopped)", "kind": "run", "stoppable": true},
       {"label": "Pick Motor: Coil Check", "kind": "run", "stoppable": false}
     ]}
  ]
}
```

| Field | Meaning |
| --- | --- |
| `busy` | Label of the test action running now, or `null`. Only one at a time. |
| `playing` | Name of the sequence playing now, or `null`. Sequences can overlap other sequences' triggers but not test actions that use the same hardware. |
| `reloading` | `true` while a saved config is being applied. Most calls answer `409` meanwhile. |
| `entries[].name` | The component's name in the config. **Use this in other calls.** Two entries are not components: `Sequences` (first) and `sounds`, the sound player (last; it has the Browse Sounds and mouth editor actions). |
| `entries[].title` | The friendly name (`display_name`, or the tidied name). For display only. |
| `entries[].status` | One line of live state, or `""`. |
| `actions[].label` | The action's full name, as the machine's menu shows it. |
| `actions[].kind` | `run` (starts and finishes by itself, or until stopped), `sequence`, `servo` (see [Servo](#servo)), `lipsync`, `browse`, `mouth` (these three belong to the [sounds](#sounds) endpoints), `config` (see [Settings](#settings)), `terminal` (needs a keyboard; can't be run here). |
| `actions[].stoppable` | `true` if `POST /api/stop` ends it. |

### `POST /api/run`
Start an action. Body: `{"entry": "<entries[].name>", "index": <position in that entry's actions>}`.

```bash
curl -H 'X-Goblin: 1' -d '{"entry":"Sequences","index":0}' http://goblin.local:8080/api/run   # play greet
```

Answers `{"ok": true}` **as soon as it has started**; it does not wait for the action to finish. Poll `GET /api/state` (`busy` / `playing` becoming `null`) or watch the [log](#log).

- `kind: sequence`: starts the sequence, as a trigger would. A second trigger while it plays is ignored by the machine.
- `kind: run`: `409` if another test action is running or a sequence is playing.
- Other kinds: `400` ("has its own page" / "needs a terminal").

### `POST /api/stop`
Stops the running test action (if stoppable) and any sound. `{"ok": true}`, also when nothing was running. A playing sequence is cut short too: it stops before its next step and is logged as `stopped`.

## Settings

### `GET /api/config/component/<name>`
The component's settings, as the page's form shows them. `<name>` is `entries[].name` (the sound player's settings, `sounds_dir` and `mouth_tracks`, are `sounds`; it has no `display_name`).

```json
{"name": "card_dispenser", "prefix": "components.card_dispenser",
 "settings": [
   {"key": "display_name", "default": "Card Dispenser", "text": "Name shown in the menu and web page",
    "value": null, "set": false, "limit": null},
   {"key": "dispense_delay", "default": 1.0, "text": "Seconds to wait between cards when dealing several",
    "value": 2.0, "set": true, "limit": [0, 600]}
 ]}
```

`set` says whether the key is in the config file; `value` is what it has there, `default` what applies otherwise. `limit` is `[min, max]` when the setting has an allowed range. A key in the file that isn't a known setting is listed with `default: null`.

### `PUT /api/config/component/<name>`
Change settings and reload the machine. Body:

```json
{"values": {"dispense_delay": 2.0, "display_name": "Left Dispenser"}, "reset": ["step_rate"]}
```

`values` are new values (each must be the same type as the default and inside `limit`); `reset` lists keys to take out of the file so the default applies. An empty `display_name` resets it. Comments in the config file are kept and the old file is saved as `config.yml.bak`. On success `{"ok": true, "message": "Saved. The new settings are in use."}`. If the new config doesn't load, the old one is put back and the answer is `400` with the reason.

### `GET /api/config/text`
The whole config file: `{"text": "…", "path": "/home/goblin/config.yml", "stamp": "a63b0cf13d4f8ae8"}`.

### `POST /api/config/check`
Check a config without saving it. Body `{"text": "…"}`. Answer `{"ok": false, "findings": [{"level": "error" | "warning", "text": "…"}]}`; `ok` is false when there is at least one error.

### `PUT /api/config/text`
Replace the whole config and reload. Body `{"text": "…", "stamp": "<from GET /api/config/text>"}`. A config with errors is not saved (`400`). If the file changed since `stamp` was read, `409` and nothing is written (this protects edits made from the menu or by hand). Without `stamp` the check is skipped. Answer as for settings.

## Setup: components, activators, sequences

These endpoints edit the config file, so nothing needs a text editor. Every change is checked first: one that would add an error (a pin another part already uses, an unknown action, a missing sound bank) is refused with `400` and a `findings` list, and the file is left alone. A change that passes is saved (the old file is kept as `.bak`) and the machine reloads. They refuse with `409` while something is running or if the file changed since it was read.

### `GET /api/catalog`
What can be added: `{"kinds": {"dispenser": [...], "animatronic": [...], "activator": [...]}}`. Each class has `class`, `plugin`, `doc`, `fields` (`key`, `default`, `text`, `limit`, `pin`, `channel`) and, for components, `actions` (`name`, `doc`, `args` with `name`, `type`, `required`, `default`).

### `GET /api/setup`
`{"stamp", "components", "activators", "sequences", "banks"}`. Components list `name`, `title`, `type`, `class`, `settings` and `used_by` (the sequences that use them). `sequences` maps each name to its [timeline](configuration.md#sequences), `{"sounds", "blocks"}`.

### Components and activators
| Request | Body |
|---|---|
| `POST /api/components` | `{"name", "kind": "dispenser" or "animatronic", "class", "settings": {}}` |
| `POST /api/components/rename` | `{"name", "new_name"}`; sequences that use it are updated |
| `POST /api/components/delete` | `{"name"}`; refused while a sequence uses it |
| `POST /api/activators` | `{"name", "class", "sequence", "settings": {}}` |
| `PUT /api/activators/<name>` | `{"sequence", "values": {}, "reset": []}` |
| `POST /api/activators/delete` | `{"name"}` |

### Sequences
| Request | Body and answer |
|---|---|
| `POST /api/sequences/check` | `{"sequence"}` answers `{"findings": [{"block": "2", "level": "error" or "warning", "text"}]}`; `block` can also be `"sounds"` or `""`. Nothing is saved. |
| `POST /api/sequences` | `{"name", "sequence"}` creates one. |
| `PUT /api/sequences/<name>` | `{"sequence", "stamp"}` replaces it; `stamp` is from `GET /api/setup`. |
| `POST /api/sequences/rename` | `{"name", "new_name"}`; activators that play it follow. |
| `POST /api/sequences/delete` | `{"name"}`; refused while an activator plays it. |
| `POST /api/sequences/run` | `{"sequence"}` tries it without saving. Not written to the play log. `POST /api/stop` ends it. |
| `POST /api/sequences/to_yaml` | `{"sequence"}` answers `{"text"}`. |
| `POST /api/sequences/from_yaml` | `{"text"}` answers `{"sequence"}`. |

## Servo

Servo "Adjust" actions have `kind: servo`. They need the hardware, so they answer `409` while an action or a sequence is running.

### `GET /api/servo?entry=<name>&index=<n>`
```json
{"title": "Mouth servo", "angle": 70, "top": 180, "sent": false, "channel": 1,
 "marks": [{"key": "c", "name": "closed", "config_key": "mouth_closed_angle", "current": 70},
           {"key": "o", "name": "open", "config_key": "mouth_open_angle", "current": 180}]}
```
`sent` is `false` until the servo has been moved at least once; `angle` is then only a starting point.

### `POST /api/servo/go`
Move it. Body `{"entry": "animatronic_body", "index": 8, "angle": 120}` → `{"angle": 120}`. The angle is rounded to a whole number and limited to 0 to `top`.

### `POST /api/servo/save`
Write marked angles to the config and reload. Body `{"entry": …, "index": …, "marked": {"mouth_open_angle": 120}}`, keyed by `marks[].config_key`. Answer as for settings.

## Sounds

### `GET /api/sounds`
```json
{"banks": [{"name": "greetings", "mode": "random", "mouth_tracks": true,
            "sounds": [{"file": "hello_01.wav", "seconds": 2.4, "mouth": true}]}],
 "lip_sync": [{"entry": "animatronic_body", "index": 10, "label": "Lip-Sync"}]}
```
`lip_sync` lists the actions that can move a mouth while a sound plays; pass its `entry` and `index` to `sounds/lipsync`.

### `POST /api/sounds/play`
Play a sound. Body `{"bank": "greetings", "file": "hello_01.wav"}` → `{"ok": true}` (returns when playback has started).

### `POST /api/sounds/lipsync`
Body `{"entry": "…", "index": n, "bank": "…", "file": "…"}` → `{"ok": true}`.

### Banks: create, rename, remove
These edit `audio_player.sound_banks` in the config (comments kept, old file saved as `config.yml.bak`) and reload the machine, so each answers like a settings save: `{"ok": true, "message": "Saved. The new settings are in use."}`. They answer `409` while an action or sequence is running. A bank name is 1 to 40 letters, digits, spaces, `_` or `-`, starting with a letter or digit; names are compared ignoring case.

| Call | Body | Notes |
| --- | --- | --- |
| `POST /api/sounds/bank` | `{"name": "goodbyes", "mode": "random"}` | `mode` is `sequential` (default) or `random`. Its folder is created when the machine reloads. `409` if the name is taken. |
| `POST /api/sounds/bank/rename` | `{"name": "goodbyes", "new_name": "farewells"}` | Renames the folder, keeps the bank's place in the file, and updates `bank_name` and `sound_types` in every sequence that plays it. `409` if the new name or its folder already exists. If the reload fails, the config and the folder are put back. |
| `POST /api/sounds/bank/delete` | `{"name": "goodbyes", "delete_files": false}` | `409` while any sequence still plays the bank (the message names them). The sound files stay on disk unless `delete_files` is true. |

### `POST /api/sounds/delete`
`{"bank", "file"}` deletes one sound and its saved mouth track. `409` if a sequence plays that exact sound by name (`bank/file`) or while something is running; `404` if it is not there. `{"ok": true, "message": ...}`.

### `GET /api/sounds/file?bank=…&file=…`
Downloads the sound (`application/octet-stream`).

### `PUT /api/sounds/upload?bank=…&file=…`
Add or replace a sound. The **body is the raw file** (not JSON, not multipart); the bank must exist. The name may use letters, digits, spaces and `. _ ( ) + -` and must end in `.mp3`, `.wav` or `.flac`. Up to 60 MB.

```bash
curl -H 'X-Goblin: 1' -X PUT --data-binary @hello_10.wav \
  'http://goblin.local:8080/api/sounds/upload?bank=greetings&file=hello_10.wav'
# {"ok": true, "replaced": false}
```

### `GET /api/mouth?bank=…&file=…` and `PUT /api/mouth?bank=…&file=…`
The mouth track of a sound. `GET` → `{"seconds": 2.4, "step": 0.05, "levels": [0, 0.3, …], "loudness": [0.1, …], "saved": true}`: `levels` is the track in use (one value, 0 to 1, per `step` seconds), `loudness` the sound's own volume curve, `saved` whether a hand-edited track exists. `PUT` with `{"levels": [0, 0.3, …]}` saves a new one → `{"ok": true}`.

## Plays

### `GET /api/stats`
Play counts from the [play log](backup-and-updates.md). `?since=<UTC ISO time, like 2026-12-01T00:00:00>` sets the start of a custom range: `in_range`, `per_sequence` and `by_status` count plays from then on (without it, all plays).

```json
{"enabled": true, "path": "/var/lib/goblin-speaks/plays.db", "today": 12, "last_7_days": 86, "total": 1204,
 "since": null, "in_range": 0, "per_sequence": [["greet", 1204]],
 "by_status": {"finished": 1190, "stopped": 8, "error": 6},
 "last_play": {"at": "2026-12-21T20:14:02Z", "sequence": "greet"},
 "refill_at": "2026-12-14T09:00:00", "since_refill": 41, "clock_unsynced": false}
```
`enabled: false` (with zeros) when the play log can't be opened. `clock_unsynced` is `true` if some plays were logged before the clock was set.

### `GET /api/plays.csv`
Every logged play as a CSV download.

### `POST /api/mark`
Record a marker in the play log, such as a refill. Body `{"label": "refill"}` (up to 60 characters; empty is `400`) → `{"ok": true}`.

## Log

### `GET /api/log?since=<n>`
The machine's output after line number `n`: `{"lines": [[17, "> Play greet"], [18, "< Play greet finished"]], "last": 18}`. Start with `since=0`, then pass the returned `last`.

### `GET /api/log/stream?since=<n>` (server-sent events)
The same lines live, as `text/event-stream`: each event is `id: <n>` and `data: <JSON string of the line>`, with a `: keep-alive` comment every 15 seconds. Reconnect with `since=` the last id you saw.

```bash
curl -N http://goblin.local:8080/api/log/stream?since=0
```

## Backups

Backups are described in [Backup and updates](backup-and-updates.md).

### `GET /api/backups`
`{"backups": [{"name": "goblin-2026-12-21.zip", "kind": "saved" | "automatic", "bytes": 482113, "modified": 1766325000.0}]}`, newest first. `saved` ones are in the account's `~/backups`, `automatic` ones are the safety copies the machine makes before a restore, update or migration.

### `POST /api/backups`
Make one. Body `{"sounds": true}` (default true) → `{"name": "goblin-….zip", "kind": "saved"}`.

### `GET /api/backups/download?kind=…&name=…`
Download a backup file.

### Restoring takes two steps
1. **Stage** it: `POST /api/restore/stage` with `{"kind": "saved", "name": "…"}`, or `POST /api/restore/upload` with the zip as the raw body. The answer says what's inside and what would change:
   ```json
   {"token": "Zk3…", "created": "2026-12-21T09:00:00", "host": "goblin-pi", "app_version": "0.0.131",
    "allow_plugins": false,
    "parts": [{"part": "config", "in_backup": true, "now": true}, {"part": "sounds", …}, {"part": "plugins", …}, {"part": "data", …}]}
   ```
   Only the newest staged backup is kept, for 10 minutes.
2. **Apply** it: `POST /api/restore/apply` with `{"token": "Zk3…", "only": ["config", "sounds"]}` (`only` optional; omit for everything in the backup). The current config, plugins and play log are backed up first, then the machine reloads. Answer `{"ok": true, "message": "Restored. …"}`.

`plugins` is code the machine would run, so it is restored through the API **only when `web.auth` is `password`** (`allow_plugins` says so); otherwise `403`. Use `goblin-speaks restore` on the machine instead.

## Updates

The API says whether there is a newer release. It cannot install one: use `goblin-speaks update` on the machine.

### `GET /api/update`
`{"channel": "stable", "pin": null, "installed": "0.0.131", "available": "v0.0.140", "state": "available", "error": null}`. `state` is `current`, `available`, `newer` (than the channel has), `none` (nothing published on the channel), `development` (not a released build) or `unknown` (GitHub could not be reached; see `error`). With `update.pin` set, `available` is the pinned release. The answer from GitHub is kept for 15 minutes; `?refresh=1` asks again.

### `POST /api/update/channel`
`{"channel": "stable"}` or `{"channel": "prerelease"}` saves `update.channel` in the config. Nothing is reloaded. → `{"ok": true, "was": "…", "stamp": "…"}`, the config's stamp before and after.

## Recipes

Play a sequence by name (find its index, then run it):

```bash
B=http://goblin.local:8080
idx=$(curl -s $B/api/state | python3 -c '
import json,sys
s=json.load(sys.stdin)
e=next(e for e in s["entries"] if e["name"]=="Sequences")
print(next(i for i,a in enumerate(e["actions"]) if a["label"]=="Play greet"))')
curl -s -H 'X-Goblin: 1' -d "{\"entry\":\"Sequences\",\"index\":$idx}" $B/api/run
```

Wait for it to finish:

```bash
while [ "$(curl -s $B/api/state | python3 -c 'import json,sys;print(json.load(sys.stdin)["playing"])')" != None ]; do sleep 0.5; done
```

Mark a refill from a button box or cron: `curl -s -H 'X-Goblin: 1' -d '{"label":"refill"}' $B/api/mark`.
