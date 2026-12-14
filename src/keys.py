"""Read single key presses from the terminal, for the interactive hardware tests."""
import os
import select
import sys
import termios
import tty
from contextlib import contextmanager


@contextmanager
def single_keys():
    """Read key presses without waiting. Yields a function that returns b'' when none is pending.

    An arrow key arrives as one multi-byte read (b'\\x1b[C' for right), a lone Esc as b'\\x1b'."""
    fd = sys.stdin.fileno()
    saved = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd)       # keys arrive one at a time; Ctrl-C still works
        def read():
            if not select.select([fd], [], [], 0)[0]:
                return b''
            data = os.read(fd, 32)
            if not data:
                raise EOFError("input closed")  # select reports a closed input as readable
            return data
        yield read
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)
