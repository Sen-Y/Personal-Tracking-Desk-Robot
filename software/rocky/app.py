"""Puts Rocky together: it sees you, feels something about it, talks, and brings you news.

The voice can plug in here: call `hear(text)` with what was said, and set `speak` to say things aloud.
"""
import re
import threading
from collections import deque
from datetime import timedelta

from robot_face.faces import FACES
from rocky_helpers import Toolbox, pieces
from rocky_helpers.google import NotReady
from rocky_helpers.news import News, Notice, clock_time
from rocky_mind import Mind
from rocky_mind.reactions import REACTIONS

BUSY = ("sleeping", "listening", "thinking", "speaking", "processing", "error")
FEELINGS = [f for f in FACES if f in """neutral happy excited laughing love curious confused surprised skeptical sad worried embarrassed annoyed
    sleepy wink proud mischievous shy determined bored mind_blown dizzy starstruck grumpy relieved suspicious pleading frustrated
    daydreaming cool scared cheeky exhausted""".split()]
PERSON = f"""You are Rocky, a small friendly desk robot with an animated face, talking out loud with the person at the desk.
Start every answer with the one feeling that fits it best and its strength from 0 to 1, in square brackets, such as [happy 0.7]. Choose from: {", ".join(FEELINGS)}.
React like a character with real opinions and moods, but stay kind and useful. Don't default to happy.
Then answer in 1 to 3 short spoken sentences, with no lists, links, emoji or symbols."""
TAG = re.compile(r"\s*\[\s*([a-z_]+)[\s,]*([01](?:\.\d+)?|\.\d+)?\s*\]\s*", re.I)
TESTS = [("missed_you", "Come back after hours"), ("praise", "Be nice"), ("insult", "Be mean"), ("sorry", "Say sorry"),
         ("peekaboo", "Peekaboo"), ("sad_news", "Bad day"), ("good_news", "Good news")]


class Rocky:
    def __init__(self, tracker, toolbox=None, client=None, mind=None, news=None, model="claude-haiku-5-5"):
        self.tracker, self.face, self.client, self.model = tracker, tracker.face, client, model
        self.toolbox = toolbox or Toolbox(client=client)
        self.mind = mind or Mind(self.face, tracker.clock, note=tracker.note)
        self.mind.listener = self._happened
        tracker.mind = self.mind
        self.news = news or News(self.toolbox.lists, self.toolbox.google, self.toolbox.weather, tracker.clock, self.toolbox.wall)
        self.speak = lambda words, feeling: None
        self.chat, self.history = deque(maxlen=30), []
        self.waiting = deque(maxlen=20)             # (notice, when it came)
        self._talking = threading.Lock()
        self._running = False
        self._busy_until = 0.0

    # --- talking ---------------------------------------------------------------------
    def hear(self, text):
        """Answer something you said. Takes as long as Claude does, so don't call it from the drawing thread."""
        text = text.strip()[:500]
        if not text:
            return ""
        with self._talking:
            self.chat.append(("You", text))
            with self.tracker.lock:
                self.mind.heard(text)
                noticed = not self.face.free
            if text.lower().strip(" .!") == "new conversation":
                self.history.clear()
                self.toolbox.new_conversation()
                return self._say("Okay, fresh start.", "relieved")
            if done := self.toolbox.answer(text):
                answer = self._say(done, "worried" if "didn't work" in done else "proud" if done[0] in "SD" else "relieved")
                self._remember(text, done)
                return answer
            if not self.client:
                return self._say("I noticed that, but I need a Claude key before I can chat.", None if noticed else "embarrassed")
            return self._think(text)

    def _think(self, text):
        with self.tracker.lock:
            self.face.show("thinking", seconds=60)
            person = f"{PERSON}\n{self.mind.describe()}"
        said = ""
        try:
            talk = pieces(self.client, self.toolbox, [*self.history[-2 * self.toolbox.memory:], {"role": "user", "content": text}], person,
                          model=self.model, max_tokens=2000, output_config={"effort": "low"})
            while True:
                try:
                    said += next(talk)
                except StopIteration as end:
                    if end.value == "refusal":
                        return self._say("Sorry, I can't help with that one.", "embarrassed")
                    break
        except Exception as problem:            # no internet, a wrong key, out of credit...
            self.tracker.note(f"Claude: {type(problem).__name__}")
            self.toolbox.ask(), self.toolbox.answer("no")
            return self._say("I couldn't reach my brain just now. Please try again.", "frustrated")
        feeling, strength, words = split(said)
        ask = self.toolbox.ask()
        words = " ".join(w for w in (words, ask) if w) or "Hmm, I lost my train of thought."
        with self.tracker.lock:
            self.mind.said(feeling, strength)
        self._remember(text, f"[{feeling} {strength}] {words}")
        return self._say(words, feeling)

    def _remember(self, asked, answered):
        self.history = (self.history + [{"role": "user", "content": asked}, {"role": "assistant", "content": answered}])[-2 * self.toolbox.memory:]
        self.toolbox.next_question()

    def _say(self, words, feeling):
        self.chat.append(("Rocky", words))
        with self.tracker.lock:
            if feeling and not self.face.asleep:
                self.face.show(feeling, seconds=max(3, len(words) / 14))    # about as long as saying it takes
        self.speak(words, feeling or "neutral")
        return words

    # --- news ---------------------------------------------------------------------------
    def tell(self, notice):
        self.waiting.append((notice, self.tracker.clock()))

    def step(self):
        """Show the next piece of news when somebody is there to see it. Call a few times a second."""
        now, chosen = self.tracker.clock(), None
        with self.tracker.lock:
            here = self.mind.present or bool(self.tracker.camera_problem)
            for item in list(self.waiting):
                notice, came = item
                if now - came > notice.fresh:
                    self.waiting.remove(item)
                    continue
                # An urgent one may cover a passing face, but never the alarm or an answer.
                room = self.face.free or (notice.urgent and self.face.name in FACES and self.face.name not in BUSY)
                if self.face.ringing or now < self._busy_until or not room or not (notice.urgent or (here and not self.face.asleep)):
                    continue
                self.waiting.remove(item)
                chosen, late = notice, now - came > 120
                data, say = dict(notice.data), notice.say
                if late and "when" in data:
                    data["when"], say = "earlier", f"Earlier: {say}"
                if notice.private and self.mind.company:
                    say = "You have something new. I'll keep it private while you have company."
                    data = {k: {"sender": "someone", "title": "Private", "event": "Private"}.get(k, v) for k, v in data.items()}
                self.face.show(notice.card, seconds=notice.seconds, **data)
                self._busy_until = now + notice.seconds + 2
                if notice.urgent and not here:              # nobody saw it, so show it again later
                    self.waiting.append((Notice(notice.card, dict(notice.data, when="earlier"), f"While you were away: {notice.say}",
                                                notice.seconds, notice.feeling, notice.private), now))
                break
        if chosen:
            self.chat.append(("Rocky", say))
            self.speak(say, chosen.feeling)

    def _happened(self, event):
        if event == "good_morning":
            threading.Thread(target=self._briefing, daemon=True).start()    # fetching must not hold up the head

    def _briefing(self):
        notice = self.briefing()
        if notice:
            self.tell(notice)

    def briefing(self):
        """The morning card and what to say with it, or None if nothing is connected."""
        box, now, parts = self.toolbox, self.toolbox.wall(), []
        weather = event = None
        try:
            if box.weather:
                w = box.weather.now()
                weather = f"{w['now']}° {w['sky']}"
                parts.append(f"It's {w['now']} degrees and {w['sky'].lower()}, with a high of {w['days'][0]['high']}.")
        except NotReady:
            pass
        try:
            if box.google:
                night = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
                events = [e for e in box.google.events(now, night) if not e["all_day"] and e["start"] > now]
                event = f"{clock_time(events[0]['start'])} {events[0]['title']}" if events else "No plans"
                parts.append(f"You have {len(events)} thing{'s' * (len(events) != 1)} today, starting with {events[0]['title']} at {clock_time(events[0]['start'])}."
                             if events else "Your calendar is clear.")
                mail = len(box.google.find_mail(News.MAIL, 10))
                if mail:
                    parts.append(f"{'At least 10' if mail == 10 else mail} important email{'s are' if mail != 1 else ' is'} waiting.")
        except NotReady:
            pass
        todos = [t["text"] for t in box.lists.todos if not t["done"]] if box.lists else []
        if todos:
            parts.append(f"First on your to-do list: {todos[0]}.")
            event = event or todos[0]
        if not parts:
            return None
        return Notice("morning", dict(time=f"{clock_time(now)} {now:%p}", weather=weather or f"{now:%A}", event=event or "Have a good day", level="normal"),
                      "Good morning. " + " ".join(parts), 14, "happy", True, fresh=3600)

    # --- the page --------------------------------------------------------------------------
    def do(self, what, value):
        """Something pressed on the monitor page."""
        if what == "say":
            if not isinstance(value, str) or not value.strip():
                raise ValueError("Type something first")
            if self._talking.locked():
                raise ValueError("Rocky is still answering")
            threading.Thread(target=self.hear, args=(value,), daemon=True).start()
        elif what == "feel":
            if value not in dict(TESTS):
                raise ValueError("Rocky doesn't know that reaction")
            with self.tracker.lock:
                if self.face.asleep:
                    raise ValueError("Rocky is asleep. Wake it first")
                self.mind.try_out(value)
        elif what == "settings":
            if not isinstance(value, dict):
                raise ValueError("settings needs names and values")
            with self.tracker.lock:
                self.face.settings.change(**value)
                self.face.settings.save()
        else:
            raise ValueError("I don't know how to do that")

    def report(self):
        with self.tracker.lock:
            s = self.face.settings
            return dict(mood=self.mind.report(), chat=list(self.chat), reactions=TESTS, news=self.news.problem,
                        settings=dict(mode=s.mode, alarm=s.alarm, brightness=s.brightness))

    # --- running ------------------------------------------------------------------------------
    def start(self):
        self._running = True
        self.news.run(self.tell, lambda: self._running)
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        import time
        problem = None
        while self._running:
            try:
                self.step()
            except Exception as trouble:
                self.tracker.note(f"Couldn't show something: {trouble!r}")
            if self.news.problem != problem:
                problem = self.news.problem
                if problem:
                    self.tracker.note(f"News: {problem}")
            time.sleep(0.25)

    def close(self):
        self._running = False
        with self.tracker.lock:
            self.mind.save()


def split(said):
    """'[proud 0.8] Done!' gives ('proud', 0.8, 'Done!')."""
    found = TAG.match(said)
    if not found:
        return "neutral", 0.5, " ".join(said.split())
    feeling = found[1].lower()
    return feeling if feeling in FEELINGS else "neutral", float(found[2] or 0.5), " ".join(TAG.sub(" ", said).split())
