"""To-dos and reminders, kept on Rocky itself."""
import threading
from datetime import datetime

from . import keep

FILE = "lists.json"


class Lists:
    def __init__(self, wall=lambda: datetime.now().astimezone()):
        self.wall, self.lock = wall, threading.RLock()
        saved = keep.read(FILE, {})
        self.todos = [t for t in saved.get("todos", []) if isinstance(t, dict) and isinstance(t.get("text"), str)]
        self.reminders = []
        for r in saved.get("reminders", []):
            try:
                self.reminders.append(dict(text=str(r["text"]), when=datetime.fromisoformat(r["when"]).astimezone()))
            except (KeyError, TypeError, ValueError):
                pass

    def _save(self):
        keep.write(FILE, dict(todos=self.todos, reminders=[dict(r, when=r["when"].isoformat()) for r in self.reminders]))

    def add(self, text):
        with self.lock:
            if len(self.todos) >= 100:
                raise ValueError("the to-do list is full")
            self.todos.append(dict(text=text[:120], done=False))
            self._save()

    def finish(self, text):
        """Tick off the best match. Gives its full text, or None."""
        wanted = set(text.lower().split())
        with self.lock:
            open_ = [t for t in self.todos if not t["done"]]
            best = max(open_, key=lambda t: len(wanted & set(t["text"].lower().split())), default=None)
            if best is None or not wanted & set(best["text"].lower().split()):
                return None
            best["done"] = True
            self.todos = [t for t in self.todos if not t["done"]] + [t for t in self.todos if t["done"]][-5:]
            self._save()
            return best["text"]

    def clear(self):
        with self.lock:
            self.todos = []
            self._save()

    def cancel(self, text=""):
        """Drop the reminders matching these words, or all of them. Gives what was dropped."""
        wanted = set(text.lower().split())
        with self.lock:
            gone = [r for r in self.reminders if wanted <= set(r["text"].lower().split())]
            self.reminders = [r for r in self.reminders if r not in gone]
            self._save()
            return gone

    def remind(self, text, when):
        if when <= self.wall():
            raise ValueError("that time has already passed")
        with self.lock:
            self.reminders.append(dict(text=text[:120], when=when))
            self.reminders.sort(key=lambda r: r["when"])
            self._save()

    def put_back(self, todos, reminders):
        """Undo a change. Reminders that already came stay gone."""
        with self.lock:
            now = self.wall()
            self.todos, self.reminders = todos, [r for r in reminders if r["when"] > now]
            self._save()

    def due(self):
        with self.lock:
            now = self.wall()
            ready = [r for r in self.reminders if r["when"] <= now]
            if ready:
                self.reminders = [r for r in self.reminders if r["when"] > now]
                self._save()
            return ready
