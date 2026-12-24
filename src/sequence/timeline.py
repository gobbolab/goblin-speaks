"""What a sequence is: a timeline. The player runs it, the check reads it and the web editor draws it as it is,
so anything that is valid here can be shown there.

    sounds: [activation, pre_fortune, fortune]     # one after another, from the start
    blocks:                                        # everything else, each saying when it starts
      - {component: body, action: animate, during: [pre_fortune, fortune]}    # along with those sounds
      - {component: dealer, action: dispense, with: fortune, wait: 0.5}       # when a sound starts
      - {sound: bell/ding, after: sounds}                                     # after all the sounds

A block starts at once unless it says otherwise:
    wait: seconds                      that long after the start, or after what `with` / `after` names
    with: bank                         when that sound starts
    after: bank | sounds | name        when that sound, all the sounds, or the block with that `name` is over
    after: [name, name]                when all of those are over
    during: [banks] | sounds           for as long as those sounds play (the action is given just that stretch)"""

SEQUENCE_KEYS = ("sounds", "blocks")
START_KEYS = ("with", "after", "wait")
COMPONENT_BLOCK_KEYS = ("component", "action", "args", "name", "during") + START_KEYS
SOUND_BLOCK_KEYS = ("sound", "name") + START_KEYS
ALL = "sounds"              # the name `after` and `during` use for all the sounds together


def bank_of(ref):
    return str(ref).partition('/')[0]


def as_list(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def sound_refs(sequence):
    """Every sound the sequence plays: 'bank' or 'bank/file'."""
    for part in _parts(sequence):
        for key in ('sounds', 'sound'):
            for ref in as_list(part.get(key)):
                if isinstance(ref, str) and not ref.startswith('$'):
                    yield ref


def has_reference(value):
    """Whether there is a '$name' anywhere in the value."""
    if isinstance(value, str):
        return value.startswith('$')
    if isinstance(value, dict):
        value = list(value.values())
    return isinstance(value, list) and any(has_reference(item) for item in value)


def components_of(sequence):
    """The component name of every block."""
    for part in _parts(sequence):
        if isinstance(part.get('component'), str):
            yield part['component']


def _parts(value):
    """Every map in a sequence that can name a sound or a component: itself and its blocks."""
    if isinstance(value, dict):
        yield value
        yield from _parts(value.get('blocks'))
    elif isinstance(value, list):
        for item in value:
            yield from _parts(item)


def rename_component(sequence, old, new):
    for part in _parts(sequence):
        if part.get('component') == old:
            part['component'] = new


def rename_bank(sequence, old, new):
    """Every place a sequence names the bank, changed in place (so a round-trip YAML document keeps its comments)."""
    def renamed(ref):
        if not isinstance(ref, str) or ref.startswith('$'):
            return ref
        name, slash, rest = ref.partition('/')
        return new + slash + rest if name == old else ref

    for part in _parts(sequence):
        for key in ('sounds', 'sound', 'during', 'with', 'after'):
            value = part.get(key)
            if isinstance(value, list):
                for index, item in enumerate(value):
                    value[index] = renamed(item)
            elif isinstance(value, str):
                part[key] = renamed(value)


def load(sequence):
    """The sequence, if it has the shape of one. ValueError if not."""
    if not isinstance(sequence, dict):
        raise ValueError("a sequence has 'sounds' (played one after another) and 'blocks', not "
                         + ("a list of steps" if isinstance(sequence, list) else repr(sequence)))
    return sequence
