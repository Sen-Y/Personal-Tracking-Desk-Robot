"""Rocky's update list: things you asked for that it can't do yet, and questions that need the internet first.

Kept on Rocky itself, in the private folder. Nothing is ever put online from here.
"""
import re
import threading
from datetime import datetime, timedelta

from . import keep

FILE = "update_list.json"
SMALL = set("a an the my your me for to of on in please can you could would it this that some".split())


def _words(text):
    return {w.rstrip("s") for w in re.findall(r"[a-z0-9]+", text.lower())} - SMALL


class Wishes:
    def __init__(self, wall=lambda: datetime.now().astimezone()):
        self.wall, self.lock = wall, threading.RLock()
        saved = keep.read(FILE, {})
        self.items = [w for w in saved.get("wishes", []) if isinstance(w, dict) and isinstance(w.get("text"), str)]
        self.questions = [q for q in saved.get("questions", []) if isinstance(q, dict) and isinstance(q.get("text"), str)]

    def _save(self):
        keep.write(FILE, dict(wishes=self.items, questions=self.questions))

    # --- things it can't do ------------------------------------------------------------
    def add(self, text, private=False):
        """Gives the entry. Asking for the same thing again only counts it."""
        text = " ".join(text.split())[:200]
        if not _words(text):
            raise ValueError("say what to add")
        with self.lock:
            for w in self.items:
                if _words(w["text"]) == _words(text):
                    w["times"] = w.get("times", 1) + 1
                    self._save()
                    return w
            if len(self.items) >= 100:
                raise ValueError("the update list is full")
            self.items.append(dict(text=text, day=f"{self.wall():%Y-%m-%d}", times=1, instead="", how="", private=private))
            self._save()
            return self.items[-1]

    def note(self, wish, instead="", how=""):
        """Keep the other way that was found."""
        with self.lock:
            wish.update(instead=instead[:600], how=how[:600], looked=True)
            self._save()

    def remove(self, text):
        """Take off the best match. Gives its text, or None."""
        with self.lock:
            best = max(self.items, key=lambda w: len(_words(text) & _words(w["text"])), default=None)
            if not best or not _words(text) & _words(best["text"]):
                return None
            self.items.remove(best)
            self._save()
            return best["text"]

    def clear(self):
        with self.lock:
            self.items = []
            self._save()

    def unsearched(self):
        """The next one nobody has looked for another way to do. Ones that may hold private details are left alone."""
        return next((w for w in self.items if not w.get("looked") and not w.get("private")), None)

    def page(self):
        """The whole list as text, to hand over when it's time to update Rocky."""
        lines = ["# Things to add to Rocky", ""]
        for w in sorted(self.items, key=lambda w: -w.get("times", 1)):
            lines.append(f"- {w['text']}" + (f" (asked {w['times']} times)" if w.get("times", 1) > 1 else "") + f", since {w.get('day', '?')}")
            lines += [f"  - {label}: {w[key]}" for label, key in (("For now", "instead"), ("To build it", "how")) if w.get(key)]
        return "\n".join(lines) if self.items else "Rocky's update list is empty."

    # --- questions for later --------------------------------------------------------------
    def later(self, question):
        with self.lock:
            if question not in [q["text"] for q in self.questions]:
                self.questions = [*self.questions, dict(text=question[:500], at=self.wall().isoformat())][-5:]
                self._save()

    def next_question(self):
        """Take the oldest one from the last day, or None."""
        with self.lock:
            while self.questions:
                q = self.questions.pop(0)
                self._save()
                try:
                    if self.wall() - datetime.fromisoformat(q["at"]) < timedelta(days=1):
                        return q["text"]
                except (KeyError, TypeError, ValueError):
                    pass
            return None

    def forget_questions(self):
        with self.lock:
            count, self.questions = len(self.questions), []
            self._save()
            return count
