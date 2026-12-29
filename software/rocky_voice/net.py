"""Is the internet there? Knowing beforehand means Rocky never freezes while it waits for a dead connection.

    net.up()            fine to go online?
    net.up("groq")      ...and has this one service been answering?
    net.failed("groq")  it didn't answer just now
    net.allowed         False is offline mode: nothing at all leaves Rocky
"""
import threading
import time

import requests

from . import config

REST = 45                               # seconds before trying something that failed again


class Net:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.reset()

    def reset(self):
        self.allowed, self.changed = True, []       # `changed` holds functions told True or False
        self._down_at, self._resting, self._watched = None, {}, False

    def up(self, service=""):
        if not self.allowed or self.clock() < self._resting.get(service, -1e9):
            return False
        # Without the watcher below there's nobody to notice it's back, so just try again after a while.
        return self._down_at is None or (not self._watched and self.clock() - self._down_at > REST)

    def failed(self, service=""):
        self._resting[service] = self.clock() + REST
        if service in ("", "claude"):
            self._set(False)

    def allow(self, on):
        before, self.allowed = self.allowed, on
        if before != on:
            self._tell(self.up())

    def _set(self, up):
        was = self._down_at is None
        self._down_at = None if up else self._down_at if self._down_at is not None else self.clock()
        if was != up and self.allowed:
            if up:
                self._resting.clear()
            self._tell(up)

    def _tell(self, up):
        for listener in list(self.changed):
            listener(up)

    @staticmethod
    def address():
        """A service Rocky already uses, or None when nothing is set up: then it never goes online at all."""
        for key, place in (("ANTHROPIC_API_KEY", "https://api.anthropic.com/"), ("GROQ_API_KEY", "https://api.groq.com/"),
                           ("GOOGLE_TTS_KEY", "https://texttospeech.googleapis.com/")):
            if config.key(key):
                return place
        return "https://api.open-meteo.com/" if (config.HOME / "place.json").exists() else None

    def check(self):
        """Look now. Any answer counts, even "not found"."""
        place = self.address()
        if self.allowed and place:
            try:
                requests.head(place, timeout=(3, 4))
                self._set(True)
            except requests.RequestException:
                self._set(False)

    def watch(self, running):
        """Keep looking in the background: every half minute, and every ten seconds while it's down."""
        def loop():
            while running():
                self.check()
                until = time.monotonic() + (30 if self._down_at is None else 10)
                while running() and time.monotonic() < until:
                    time.sleep(0.5)
        self._watched = True
        threading.Thread(target=loop, daemon=True).start()


net = Net()
