"""Puts Rocky together: it sees you, feels something about it, talks, and brings you news.

Without a microphone and speaker it's the same Rocky, but you type and read.
"""
import queue
import threading
import time
from collections import deque
from dataclasses import asdict
from datetime import timedelta

from robot_face.faces import FACES
from rocky_helpers import Toolbox
from rocky_helpers.google import NotReady
from rocky_helpers.news import News, Notice, clock_time
from rocky_helpers.talk import another_way
from rocky_helpers.toolbox import text, tool
from rocky_helpers.wishes import Wishes
from rocky_mind import Mind
from rocky_voice import config
from rocky_voice.brain import Brain
from rocky_voice.button import connect
from rocky_voice.chat import Chat
from rocky_voice.net import net
from rocky_voice.skills import Skills
from rocky_voice.robot import MIC_OFF
from rocky_voice.store import Memory, Usage

from .chores import Chores
from .switches import Switches
from .talker import Talker

BUSY = ("sleeping", "listening", "thinking", "speaking", "processing", "error")
WISH_SEARCHES = 5                       # a day, at about a cent or two each
ALONE = 10 * 60                         # seconds without you before it dozes off
GREETINGS = ("hello", "back", "welcome_back", "missed_you", "good_morning")
TESTS = [("missed_you", "Come back after hours"), ("praise", "Be nice"), ("insult", "Be mean"), ("sorry", "Say sorry"),
         ("peekaboo", "Peekaboo"), ("sad_news", "Bad day"), ("good_news", "Good news")]


class Rocky:
    def __init__(self, tracker, toolbox=None, client=None, mind=None, news=None, voice=None):
        """`voice` is a dictionary with the microphone, speaker and so on, from `voice_parts`."""
        self.tracker, self.face = tracker, tracker.face
        self.toolbox = toolbox or Toolbox()
        self.mind = mind or Mind(self.face, tracker.clock, note=tracker.note)
        self.mind.listener = self._happened
        tracker.mind = self.mind
        self.news = news or News(self.toolbox.lists, self.toolbox.google, self.toolbox.weather, tracker.clock, self.toolbox.wall)
        self.chat = deque(maxlen=30)
        voice = dict(voice or {})
        memory, usage = voice.pop("memory", None) or Memory(config.HOME / "memory.json"), voice.pop("usage", None) or Usage(config.HOME / "usage.json")
        brain = Brain(memory, usage, client, self.toolbox, self._feelings)
        skills = Skills(memory, clock=tracker.clock, wall=self.toolbox.wall, effects=voice.get("effects"))
        skills.lists, skills.weather, skills.body, skills.briefing = self.toolbox.lists, self.toolbox.weather, self._with_face, self.briefing
        self.talker = Talker(self, memory, skills, brain, **voice)
        self.wishes = Wishes(self.toolbox.wall)
        self.switches, self.chores = Switches(self), Chores(self)
        self.smalltalk = Chat(skills.rng, lambda: self.face.mood)
        skills.first = lambda words, said: self.switches.answer(words) or self.chores.answer(words, said)
        skills.choices, skills.put_back = self._choices, self._put_back
        skills.clock_sure, skills.allowed = config.clock_sure, self.switches.allowed
        self.news.off = lambda what: not self.switches.allowed({"mail": "email"}.get(what, what))
        self.face.changed = self.face.settings.save
        self._give_claude_tools()
        self._searching, self._search_at = False, 0.0
        self.dozing = False                         # fell asleep because nobody was there
        self.ended = lambda: None                   # called when it was told to shut down
        self.waiting = deque(maxlen=20)             # (notice, when it came)
        self._alone_since = tracker.clock()
        self._running, self._threads = False, []
        self._busy_until = 0.0

    # --- talking ---------------------------------------------------------------------
    def hear(self, text):
        """Something you typed. The answer comes on the talking thread."""
        try:
            self.talker.typed(text.strip()[:500])
        except queue.Full:
            raise ValueError("Rocky is still answering") from None

    def _with_face(self, use):
        with self.tracker.lock:
            return use(self.face)

    def _choices(self):
        """Every setting and switch, so "undo that" can put them back."""
        with self.tracker.lock:
            return {("switch", s.name): bool(s.get()) for s in self.switches.all.values() if s.name != "microphone"} | {("setting", k): v for k, v in asdict(self.face.settings).items()}

    def _put_back(self, old):
        """`old` holds only what changed. Undoing never starts the motors."""
        for (kind, name), value in old.items():
            if kind == "switch" and not (name == "motors" and value):
                self.switches.flip(name, value)
        if settings := {name: value for (kind, name), value in old.items() if kind == "setting"}:
            with self.tracker.lock:
                self.face.settings.change(**settings)
                self.face.settings.save()
                if "alarm" in settings:
                    self.face.alarm_changed()

    def _feelings(self):
        with self.tracker.lock:
            return self.mind.describe()

    def _give_claude_tools(self):
        """So a loose sentence still works, and nothing Rocky can't do is forgotten."""
        names = ", ".join(self.switches.all)
        self.toolbox.extra = {
            "switch": (tool("switch", f"Turn a part of yourself on or off, or see what is on. Parts: {names}.", part=text("One of the parts, or 'all' with 'check'"),
                            to=text("on, off or check")), self._claude_switch),
            "set_alarm": (tool("set_alarm", "Set the alarm clock that wakes the person.", time=text("24-hour, such as 07:30"), days=text("once, daily or weekdays")), self._claude_alarm),
            "add_to_update_list": (tool("add_to_update_list", "Write down something the person asked you to do that none of your tools can do, so it can be built into you later. Not for questions you can simply answer.",
                                        wish=text("What they wanted, in a few words")), self._claude_wish),
            "read_update_list": (tool("read_update_list", "Read the list of things you couldn't do, with any other ways found."), lambda: self.wishes.page()),
        }

    def _claude_switch(self, part, to):
        if to == "check":
            return {s["name"]: "on" if s["on"] else "off" for s in self.switches.report()}
        s = self.switches.find(part.lower())
        if not s or to not in ("on", "off"):
            raise ValueError("use one of the parts, and on, off or check")
        if s.ready():
            raise ValueError(s.ready())
        if (s.careful and to == "on") or self.toolbox.private:       # an email must not be able to open the camera
            return self.toolbox._hold(f"Turn {to} the {s.name}?", lambda: self.switches.flip(s.name, to == "on"), f"Okay, {s.name} {to}.")
        self.switches.flip(s.name, to == "on")
        return "Done."

    def _claude_alarm(self, time, days):
        with self.tracker.lock:
            if not time:
                raise ValueError("say what time")
            self.face.settings.change(alarm=time, alarm_days=days)
            self.face.settings.save()
            self.face.alarm_changed()
        return "Set."

    def _claude_wish(self, wish):
        self.wishes.add(wish, private=bool(self.toolbox.private))
        return ("Written down. Say so in a few words, never pretend you did it, and give them another way: do or offer the nearest thing your tools can do, "
                "or use look_up once to find an easy free way they can do it themselves.")

    # --- news ---------------------------------------------------------------------------
    def tell(self, notice):
        if not notice.urgent and not self.switches.allowed("news"):
            return
        self.waiting.append((notice, self.tracker.clock()))

    def step(self):
        """Show the next piece of news when somebody is there to see it. Call a few times a second."""
        now, chosen = self.tracker.clock(), None
        with self.tracker.lock:
            here = self.mind.present or bool(self.tracker.camera_problem) or not self.tracker.watching
            self.switches.tick()
            self.chores.tick()
            self._doze(here, now)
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
        if here and not self.face.asleep and net.up("claude"):
            self._catch_up(now)
        if chosen and say:
            self.talker.announce(say, chosen.feeling, chosen.urgent)     # reminders you set are said even in quiet time

    def _catch_up(self, now):
        """Back online: answer what had to wait, and look for other ways to do what Rocky couldn't."""
        t = self.talker
        if t.busy or not t.errands.empty() or not self.face.free or self.waiting or t.quiet() or t.state == MIC_OFF:
            return
        if self.wishes.questions and t.brain.ready():
            if question := self.wishes.next_question():
                t.errands.put(lambda: t.answer_later(question))
        elif now >= self._search_at and not self._searching and self.wishes.unsearched() and self.switches.allowed("web search") and t.brain.ready():
            self._search_at = now + 60
            if t.brain.usage.take("wish searches", 1, WISH_SEARCHES, every="day"):
                self._searching = True
                threading.Thread(target=self._search, args=(self.wishes.unsearched(),), daemon=True).start()

    def _search(self, wish):
        try:
            now, build = another_way(self.talker.brain.client, config.FAST, wish["text"])
            self.wishes.note(wish, now or wish.get("instead", ""), build)
            if now:
                self.tell(Notice("todo", dict(items=[(wish["text"], False)]), f"I found another way to {wish['text']}. {now}", 12, "proud", False))
        except Exception as problem:                # try again later, with nothing lost
            self._search_at = self.tracker.clock() + 1800
            self.tracker.note(f"Couldn't look for another way: {type(problem).__name__}")
        finally:
            self._searching = False

    def _net_changed(self, up):
        self.tracker.note("Back online" if up else "Offline: everything on board still works" if net.allowed else "Offline mode: nothing leaves Rocky")

    def _doze(self, here, now):
        """Fall asleep after a while alone. Seeing you ends it, unless you or the clock said to sleep."""
        if here or not self.switches.allowed("dozing") or self.talker.busy or self.talker.background or self.face.ringing:
            self._alone_since = now
        if not self.face.asleep:
            self.dozing = False
            if now - self._alone_since > ALONE:
                self.face.sleep()
                self.dozing = True

    def _happened(self, event):
        if event in GREETINGS and self.dozing and self.face.asleep and not self.face.settings.bedtime(self.face.wall()):
            self.dozing = False
            self.face.wake()
            self.mind.roused()
        if event == "good_morning" and self.switches.allowed("morning briefing"):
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
            self.hear(value)
        elif what == "press":
            if value not in ("", "m") or (value == "m" and not self.talker.aloud):
                raise ValueError("Rocky has no such button")
            self.talker.press(value)
        elif what == "switch":
            if not (isinstance(value, list) and len(value) == 2 and value[0] in self.switches.all and isinstance(value[1], bool)):
                raise ValueError("There is no such switch")
            if reason := self.switches.all[value[0]].ready():
                raise ValueError(reason)
            self.switches.flip(*value)
        elif what == "learned":
            if not isinstance(value, str) or not self.wishes.remove(value):
                raise ValueError("That isn't on the update list")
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
                if "alarm" in value and "alarm_days" not in value:
                    value = dict(value, alarm_days="daily")     # the page says nothing about once
                self.face.settings.change(**value)
                self.face.settings.save()
                if "alarm" in value:
                    self.face.alarm_changed()
        else:
            raise ValueError("I don't know how to do that")

    def report(self):
        with self.tracker.lock:
            s = self.face.settings
            return dict(mood=self.mind.report(), chat=list(self.chat), reactions=TESTS, news=self.news.problem, ears=self.talker.ears, ringing=self.face.ringing, busy=self.talker.busy,
                        switches=self.switches.report(), updates=[w["text"] for w in self.wishes.items], update_page=self.wishes.page(), online=net.up(), waiting=len(self.wishes.questions),
                        settings=dict(mode=s.mode, alarm=s.alarm, alarm_days=s.alarm_days, brightness=s.brightness))

    # --- running ------------------------------------------------------------------------------
    def start(self):
        self._running = True
        net.changed.append(self._net_changed)
        net.watch(lambda: self._running)
        if not config.clock_sure():
            self.tracker.note("The clock may be wrong until Rocky has been online")
        self._head = connect(self.talker)           # the touch spot, on a Pi. Kept, or it stops working
        self.news.run(self.tell, lambda: self._running)
        self._threads = [threading.Thread(target=job, daemon=True) for job in (self._loop, self._talk)]
        for thread in self._threads:
            thread.start()

    def _talk(self):
        talker = self.talker
        while self._running and talker.running.is_set():
            try:
                talker.run()
            except Exception as problem:            # an unplugged microphone must not end everything
                self.tracker.note(f"Talking stopped for a moment: {type(problem).__name__}: {problem}")
                time.sleep(2)
        if talker.shutdown:
            self.ended()

    def _loop(self):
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
        self.talker.stop.set()
        self.talker.running.clear()
        for thread in self._threads:
            thread.join(4)
        with self.tracker.lock:
            self.mind.save()



def voice_parts(tracker):
    """The real microphone, speaker and voice. Raises RuntimeError with what's missing."""
    from rocky_voice import download
    from rocky_voice.ears import Listener, Mic, Wake, Words
    from rocky_voice.sounds import Sounds
    from rocky_voice.voice import Speaker, Voice

    from .talker import SharedFace
    if missing := [w for w in download.FILES if not download.folder(w).exists()]:
        raise RuntimeError(f"The voice needs its models ({', '.join(missing)}). Run: python -m rocky_voice.download")
    try:
        import sounddevice
        sounddevice.query_devices(kind="input"), sounddevice.query_devices(kind="output")
        memory, usage = Memory(config.HOME / "memory.json"), Usage(config.HOME / "usage.json")
        return dict(memory=memory, usage=usage, voice=Voice(usage), speaker=Speaker(SharedFace(tracker)), mic=Mic(), wake=Wake(memory.names),
                    listener=Listener(), words=Words(lambda: memory.names), effects=Sounds())
    except ImportError as problem:
        raise RuntimeError(f"The voice needs more packages ({problem.name}). Run: pip install -r rocky_voice/requirements.txt") from None
    except Exception as problem:
        raise RuntimeError(f"No microphone or speaker: {problem}") from None
