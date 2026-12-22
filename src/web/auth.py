"""Password check, sessions and login throttling for the web page. Standard library only."""
import hashlib
import hmac
import os
import secrets
import threading
import time

SCRYPT = dict(n=2 ** 14, r=8, p=1)
SESSION_HOURS = 12
FAILS_ALLOWED = 5
LOCK_SECONDS = 60


def hash_password(password):
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, dklen=32, **SCRYPT)
    return f"scrypt${SCRYPT['n']}${SCRYPT['r']}${SCRYPT['p']}${salt.hex()}${digest.hex()}"


def check_password(password, stored):
    try:
        kind, n, r, p, salt, digest = str(stored).split("$")
        if kind != "scrypt":
            return False
        calculated = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), dklen=len(digest) // 2,
                                    n=int(n), r=int(r), p=int(p))
        return hmac.compare_digest(calculated.hex(), digest)
    except (ValueError, TypeError):
        return False


class Sessions:
    """Random tokens kept in memory only: a restart of the machine logs everyone out."""

    def __init__(self, hours=SESSION_HOURS):
        self._tokens = {}
        self._lock = threading.Lock()
        self._lifetime = hours * 3600

    def start(self):
        token = secrets.token_urlsafe(32)
        with self._lock:
            now = time.monotonic()
            self._tokens = {t: end for t, end in self._tokens.items() if end > now}
            self._tokens[token] = now + self._lifetime
        return token

    def valid(self, token):
        with self._lock:
            end = self._tokens.get(token or "")
            return end is not None and end > time.monotonic()

    def end(self, token):
        with self._lock:
            self._tokens.pop(token or "", None)


class Throttle:
    """After a few wrong passwords from one address, that address waits a minute."""

    def __init__(self, allowed=FAILS_ALLOWED, lock_seconds=LOCK_SECONDS, clock=time.monotonic):
        self._fails, self._until = {}, {}
        self._allowed, self._lock_seconds, self._clock = allowed, lock_seconds, clock
        self._lock = threading.Lock()

    def wait_time(self, address):
        with self._lock:
            return max(0, int(self._until.get(address, 0) - self._clock() + 0.999))

    def failed(self, address):
        with self._lock:
            self._fails[address] = self._fails.get(address, 0) + 1
            if self._fails[address] >= self._allowed:
                self._fails[address] = 0
                self._until[address] = self._clock() + self._lock_seconds

    def succeeded(self, address):
        with self._lock:
            self._fails.pop(address, None)
            self._until.pop(address, None)
