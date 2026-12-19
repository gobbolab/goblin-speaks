"""What the menu's log opens with: the logo, the version and what was loaded."""
from terminal_helper import LOGO


def summary_lines(player):
    """A short account of what was loaded, from the player itself."""
    components = dict(player.components)
    audio = components.pop('audio', None)
    lines = [f"Components ({len(components)})"]
    lines += [f"    {name}   {type(component).__name__}" for name, component in components.items()]
    if audio is not None:
        banks = list(getattr(audio, 'bank_names', []))
        total = sum(len(audio.bank(name)) for name in banks)
        lines += ["", f"Sounds: {total} files in {len(banks)} banks"]
        for name in banks:
            bank = audio.bank(name)
            tracks = "mouth tracks on" if bank.makes_mouth_tracks else "mouth tracks off"
            lines.append(f"    {name}   {len(bank)} files, {tracks}")
    activators = [type(activator).__name__ for activator in getattr(player, 'activators', [])]
    lines += ["", f"Activators: {', '.join(activators) if activators else 'none'}"]
    sequences = player.sequence_names
    lines.append(f"Sequences: {', '.join(sequences) if sequences else 'none'}")
    return lines


PROBLEM_WORDS = ("error", "warning", "failed", "not found", "could not")


def startup_lines(player, version, loading_output=""):
    """What the log opens with: the logo, the version, a short account of what was loaded, and any line the
    components printed while loading that looks like a problem. The rest of the loading output is left out."""
    lines = LOGO.strip("\n").splitlines()
    lines.append(f"    Penny Arcade Framework - {version}".rstrip(" -"))
    lines += [""] + summary_lines(player)
    problems = [line.rstrip() for line in loading_output.splitlines()
                if any(word in line.lower() for word in PROBLEM_WORDS)]
    if problems:
        lines += ["", "While loading:"] + [f"    {line.strip()}" for line in problems]
    return lines
