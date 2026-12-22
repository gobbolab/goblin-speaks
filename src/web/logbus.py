"""The machine's output, kept in memory so the web page can show it live as well as the terminal."""
import sys
import threading
from collections import deque

LINES = 2000


class LogBus:
    def __init__(self, limit=LINES):
        self._lines = deque(maxlen=limit)       # (number, text)
        self._next = 1
        self._condition = threading.Condition()
        self._partial = ""

    def write(self, text):
        with self._condition:
            self._partial += text
            *complete, self._partial = self._partial.split("\n")
            for line in complete:
                self._lines.append((self._next, line.rstrip("\r")))
                self._next += 1
            if complete:
                self._condition.notify_all()

    def since(self, number):
        """[(number, text)] after `number`, and the number of the last line."""
        with self._condition:
            lines = [(n, t) for n, t in self._lines if n > number]
            return lines, self._next - 1

    def wait(self, number, timeout):
        """Block until there are lines after `number` or the timeout passes; then the same as since()."""
        with self._condition:
            if self._next - 1 <= number:
                self._condition.wait(timeout)
        return self.since(number)


class _Tee:
    """Passes everything on to the real stream and keeps a copy in the bus."""

    def __init__(self, stream, bus):
        self._stream, self._bus = stream, bus

    def write(self, text):
        try:
            self._bus.write(text)
        except Exception:
            pass
        return self._stream.write(text)

    def __getattr__(self, name):
        return getattr(self._stream, name)


def install(bus):
    """Make print() and tracebacks reach the bus too. Returns a function that puts the streams back."""
    out, err = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = _Tee(out, bus), _Tee(err, bus)

    def undo():
        if isinstance(sys.stdout, _Tee):
            sys.stdout = out
        if isinstance(sys.stderr, _Tee):
            sys.stderr = err
    return undo
