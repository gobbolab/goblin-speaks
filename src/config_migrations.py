"""Moves a config file from one format version to the next.

Each step takes the ConfigFile (so comments survive) and returns a list of lines saying what it changed.
A release that renames, moves or removes a setting adds a step here and raises config.CONFIG_VERSION by one."""
from config import CONFIG_VERSION


def _from_0(file):
    """Version 0 is any file from before config_version existed. Its format is version 1's, so only the
    number is added."""
    return []


def _sound_steps(steps):
    for step in steps if isinstance(steps, list) else []:
        if isinstance(step, dict):
            if 'parallel' in step:
                yield from _sound_steps(step['parallel'])
            else:
                yield step


def _from_1(file):
    """Version 2 plays sounds with `sound:` steps. The old form, `component: audio` with the action play or
    play_sequence, becomes `sound: bank` / `sound: bank/file` / `sound: [bank, bank]`, with `block`, `output` and
    `delay` kept. A step that cannot be turned into one is left alone, and listed."""
    notes = []
    sequences = file.data.get('sequences')
    for name, steps in (sequences.items() if isinstance(sequences, dict) else []):
        for index, step in enumerate(_sound_steps(steps), 1):
            if step.get('component') != 'audio':
                continue
            args = step.get('args') or {}
            action = step.get('action')
            if action == 'play' and isinstance(args.get('bank_name'), str) and set(args) <= {'bank_name', 'file_name', 'block'}:
                ref = args['bank_name'] + (f"/{args['file_name']}" if isinstance(args.get('file_name'), str) else '')
            elif action == 'play_sequence' and isinstance(args.get('sound_types'), list) and set(args) <= {'sound_types', 'block'}:
                ref = list(args['sound_types'])
            else:
                notes.append(f"sequences.{name}: step {index} plays audio in a way that has no new form; "
                             "rewrite it as 'sound: <bank>' by hand")
                continue
            block = args.get('block')
            for key in ('component', 'action', 'args'):
                step.pop(key, None)
            step.insert(0, 'sound', ref)
            if block is not None:
                step.insert(1, 'block', block)
            notes.append(f"sequences.{name}: step {index} is now 'sound: {ref}'")
    return notes


MIGRATIONS = {0: _from_0, 1: _from_1}       # version it starts from -> step to the next version


def migrate(file):
    """Bring `file` (a ConfigFile) up to CONFIG_VERSION. Returns what changed; saving is the caller's job."""
    notes = []
    version = file.version
    while version < CONFIG_VERSION:
        notes += MIGRATIONS[version](file)
        version += 1
    file.set_version(CONFIG_VERSION)
    return notes
