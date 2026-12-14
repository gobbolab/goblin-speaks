"""Move a servo one degree at a time to find the angles to put in the config."""
import time

ARROWS = {b'\x1b[C': 1, b'\x1b[D': -1, b'\x1b[A': 10, b'\x1b[B': -10}      # right, left, up, down
LETTERS = {b'+': 1, b'=': 1, b'-': -1, b'_': -1, b']': 10, b'[': -10}


def adjust_servo(servo, label, base_angle, marks, read_key, out=print):
    """Jog `servo` with the keyboard and return {config key: angle} for the angles the user marked.

    base_angle is where it starts from while the servo has never been told an angle.
    marks is [(key letter, what it is, config key)], for example [("c", "closed", "mouth_closed_angle")].
    read_key is the function from keys.single_keys()."""
    top = getattr(servo, 'actuation_range', None) or 180
    marked = {}                      # config key -> angle
    sent = servo.angle is not None
    angle = int(round(servo.angle if sent else base_angle))
    typing = None                    # digits typed after 'g', or None
    letters = {mark_key.encode(): (what, config_key) for mark_key, what, config_key in marks}

    def show(note=""):
        shown = f"{angle:3d}°" if sent else f"{angle:3d}° (not sent yet; the first move sends it)"
        marked_text = "  ".join(f"{what} {marked[key]}°" for _, what, key in marks if key in marked)
        text = f"\r{label}: {shown}   {marked_text}   {note}"
        out(text.ljust(79), end="", flush=True)

    def move_to(new_angle):
        nonlocal angle, sent
        angle = max(0, min(top, int(new_angle)))
        servo.angle = angle
        sent = True

    out(f"{label} servo. Left / right: 1 degree.  Up / down: 10 degrees.  g: type an angle.")
    out("  " + "   ".join(f"{k}: mark as {what}" for k, what, _ in marks)
        + "   t: swap between the marks   q or Esc: finish")
    show()
    while True:
        key = read_key()
        if not key:
            time.sleep(0.02)
            continue
        if typing is not None:                       # entering an angle
            if key.isdigit() and len(typing) < 3:
                typing += key.decode()
            elif key in (b'\x7f', b'\x08'):
                typing = typing[:-1]
            elif key in (b'\r', b'\n'):
                if typing:
                    move_to(int(typing))
                typing = None
            elif key == b'\x1b':
                typing = None
            if typing is None:
                show()
            else:
                out(f"\r{label}: go to angle: {typing}_".ljust(79), end="", flush=True)
            continue
        if key in (b'q', b'Q', b'\x1b'):
            break
        step = ARROWS.get(key) or LETTERS.get(key)
        if step:
            move_to(angle + step)
            show("(limit)" if angle in (0, top) else "")
        elif key in (b'g', b'G'):
            typing = ""
            out(f"\r{label}: go to angle: _".ljust(79), end="", flush=True)
        elif key.lower() in letters:
            what, config_key = letters[key.lower()]
            if sent:
                marked[config_key] = angle
                show(f"marked {what}")
            else:
                show("move it first")
        elif key in (b't', b'T'):
            if len(marked) < 2:
                show("mark both angles first")
            else:
                others = [a for a in marked.values() if a != angle] or list(marked.values())
                move_to(others[0])
                show()
    out("")
    return marked
