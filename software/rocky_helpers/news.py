"""Things worth telling you without being asked: reminders, events, important mail and rain. No Claude, so no cost."""
import threading
import time
from dataclasses import dataclass
from datetime import timedelta

from .google import NotReady


@dataclass
class Notice:
    card: str                               # which card to show, with its data
    data: dict
    say: str
    seconds: float = 12
    feeling: str = "happy"
    private: bool = True                    # hide the details when somebody else is there
    urgent: bool = False                    # show it right away, even asleep or with nobody there
    fresh: float = 12 * 3600                # seconds it stays worth telling


def clock_time(moment):
    return f"{moment.hour % 12 or 12}:{moment:%M}"


class News:
    MAIL = "is:unread is:important in:inbox newer_than:1d"

    def __init__(self, lists=None, google=None, weather=None, clock=time.monotonic, wall=None):
        self.lists, self.google, self.weather, self.clock = lists, google, weather, clock
        self.wall = wall or lists.wall
        self._told, self._mail, self._events = set(), None, []
        self._next = {"mail": 0, "events": 0, "weather": 60}
        self._begun = clock()
        self.off = lambda what: False                   # says which of mail, calendar and weather are switched off
        self.events_at = None
        self._rain_day = None
        self._problems = {}

    @property
    def problem(self):
        """What isn't working, or None."""
        return next(iter(self._problems.values()), None)

    def check(self):
        """Everything new since last time. Quick unless something is due to be fetched."""
        found = []
        for r in self.lists.due() if self.lists else ():
            late = self.wall() - r["when"] > timedelta(minutes=5)
            found.append(Notice("reminder", dict(text=r["text"], when="missed" if late else "now", level="urgent"),
                                f"{'I missed this one while I was off' if late else 'Reminder'}: {r['text']}.", 20, "excited", False, True))
        for what, every, job in (("events", 300, self._fetch_events), ("mail", 600, self._new_mail), ("weather", 1800, self._rain)):
            if self.clock() - self._begun >= self._next[what]:
                self._next[what] = self.clock() - self._begun + every
                try:
                    if self.off({"events": "calendar"}.get(what, what)):
                        self._events = [] if what == "events" else self._events
                        self._problems.pop(what, None)
                        continue
                    found += job() or []
                    self._problems.pop(what, None)
                except NotReady as problem:
                    self._problems[what] = str(problem)
        return found + self._soon()

    def plans(self, day):
        """The day's events from the last look at the calendar."""
        return [e for e in self._events if e["start"].date() == day and e["start"] > self.wall()]

    def _fetch_events(self):
        if self.google:
            self._events = [e for e in self.google.events(self.wall(), self.wall() + timedelta(days=2), 50) if not e["all_day"]]
            self.events_at = self.wall()

    def _soon(self):
        found = []
        for e in self._events:
            left = (e["start"] - self.wall()).total_seconds() / 60
            stage = 2 if 0 < left <= 2 else 10 if 2 < left <= 10 else None
            key = (e["id"], e["start"], stage)
            if stage and key not in self._told:
                self._told.add(key)
                minutes = max(1, round(left))
                found.append(Notice("event", dict(time=clock_time(e["start"]), title=e["title"], when=f"in {minutes} min", level="urgent" if stage == 2 else "normal"),
                                    f"{e['title']} in {minutes} minute{'s' * (minutes != 1)}.", 15, "determined", fresh=90))
        return found

    def _new_mail(self):
        if not self.google:
            return []
        mail = self.google.find_mail(self.MAIL, 5)
        ids = {m["id"] for m in mail}
        fresh, self._mail = [] if self._mail is None else [m for m in mail if m["id"] not in self._mail], (self._mail or set()) | ids
        if not fresh:
            return []
        first, more = fresh[0], len(fresh) - 1
        return [Notice("message", dict(sender=first["sender"], level="normal"),
                       f"New email from {first['sender']}{f' and {more} more' if more else ''}.", 12, "curious")]

    def _rain(self):
        from . import keep
        from .weather import PLACE
        if not self.weather or not keep.read(PLACE, {}):
            return []
        chances, today = self.weather.now()["rain_next_hours"], self.wall().date()
        if max(chances[1:3], default=0) < 60 or self._rain_day == today:
            return []
        self._rain_day = today
        return [Notice("rain", dict(when="in 1-2 hours", level="low"), "It looks like rain in the next couple of hours.", 10, "worried", False)]

    def run(self, tell, running, every=5):
        """Keep checking in the background. `tell` gets each Notice."""
        def loop():
            while running():
                try:
                    for notice in self.check():
                        tell(notice)
                    self._problems.pop("news", None)
                except Exception as problem:            # one bad reply must not end the reminders
                    self._problems["news"] = f"{type(problem).__name__}: {problem}"
                time.sleep(every)
        thread = threading.Thread(target=loop, daemon=True)
        thread.start()
        return thread
