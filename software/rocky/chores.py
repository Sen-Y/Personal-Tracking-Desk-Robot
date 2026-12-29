"""Jobs Rocky does by itself, with no internet and no Claude: lists, reminders, the alarm, the screen, looking around."""
import re
from datetime import datetime, timedelta
from pathlib import Path

from robot_face.faces import FACES
from rocky_helpers import weather
from rocky_helpers.google import NotReady
from rocky_voice import sums, when
from rocky_voice.net import net
from rocky_voice.reply import Reply
from rocky_voice.skills import listed, number, spoken, words

LIST = r"(?:to do |to dos |shopping |grocery |groceries )?list|to dos?"
PARTS = {"left": (-35, 0), "right": (35, 0), "up": (0, 12), "down": (0, -12), "straight ahead": (0, 0), "forward": (0, 0), "ahead": (0, 0), "to the front": (0, 0)}
UPDATES = r"(?:update|upgrade|wish|wishes|feature) list|list (?:of things )?for (?:your |the |rocky )*updates?"


def cap(text):
    return text[:1].upper() + text[1:]


class Chores:
    def __init__(self, rocky):
        self.rocky, self.box = rocky, rocky.toolbox
        self.lists, self.wishes = rocky.toolbox.lists, rocky.wishes
        self.face, self.settings = rocky.tracker.face, rocky.tracker.face.settings
        self.began = None                   # the stopwatch
        self.looking = None                 # when to go back to following you

    def answer(self, t, said):
        for job in (self._updates, self._alarm, self._reminders, self._todos, self._screen, self._look, self._see, self._stopwatch, self._focus, self._weather, self._plans, self._about):
            if reply := job(t, said):
                return reply
        found = sums.answer(t, said, self.box.wall())
        return Reply(found, "proud", 0.4) if found else None

    def tick(self):
        if self.looking is not None and self.rocky.tracker.clock() > self.looking:
            self.looking = None
            self.rocky.tracker.follow(True)

    def _next(self, fn):
        """What to do with the next thing said. It gets the tidied words and may give None to pass."""
        self.rocky.talker.skills.then = fn

    def _moment(self, naive):
        """Clock changes in spring and autumn are why this isn't simply the same offset as now."""
        now = self.box.wall()
        real = naive.replace(tzinfo=None).astimezone()
        return real if datetime.now().astimezone().utcoffset() == now.utcoffset() else naive.replace(tzinfo=now.tzinfo)

    def _find(self, text, **how):
        moment, rest = when.find(text, self.box.wall().replace(tzinfo=None), **how)
        return moment, rest

    # --- the list for the next update ---------------------------------------------------------------
    def _updates(self, t, said):
        w = self.wishes
        if m := re.fullmatch(rf"(?:add|put|write) (.+?) (?:to|on|onto|in) (?:your|my|the) (?:{UPDATES})", t):
            w.add(m[1])
            return Reply(f"Added to my update list: {m[1]}.", "excited", 0.5)
        if re.fullmatch(rf"(?:what's|what is|read|show|read me|tell me|show me)(?: me)?(?: on| in)? (?:your|my|the) (?:{UPDATES})|what (?:can't|cannot) you do(?: yet)?", t):
            if not w.items:
                return Reply("My update list is empty. When you ask for something I can't do, I'll write it there.", "neutral", 0.4)
            newest = [i["text"] for i in w.items][-4:][::-1]
            more = f", and {len(w.items) - 4} more" if len(w.items) > 4 else ""
            return Reply(f"{len(w.items)} thing{'s' * (len(w.items) != 1)} to learn: {listed(newest) if not more else ', '.join(newest)}{more}.", "determined", 0.5)
        if m := re.fullmatch(rf"(?:remove|delete|take|cross|tick)(?: off)? (.+?) (?:from|off|on)(?: of)? (?:your|my|the) (?:{UPDATES})", t):
            gone = w.remove(m[1])
            return Reply(f"Removed: {gone}." if gone else "I don't see that on my update list.", "relieved" if gone else "confused", 0.4)
        if re.fullmatch(rf"(?:clear|empty|delete|erase) (?:your|my|the) (?:{UPDATES})", t):
            self.rocky.talker.skills.unsure = lambda: (w.clear(), Reply("My update list is empty.", "relieved", 0.4))[1]
            return Reply("Clear my whole update list? Yes or no.", "worried", 0.5)
        if re.fullmatch(r"(?:forget|cancel|drop|clear) (?:my |the |those )?questions", t):
            return Reply("Okay, I dropped them." if w.forget_questions() else "I wasn't holding any questions.", "neutral", 0.4)

    # --- the alarm ---------------------------------------------------------------------------------------
    def alarm_words(self):
        at, days = self.settings.alarm, self.settings.alarm_days
        hour, minute = map(int, at.split(":"))
        time = f"{hour % 12 or 12}{f':{minute:02}' if minute else ''} {'AM' if hour < 12 else 'PM'}"
        return time + {"daily": " every day", "weekdays": " on weekdays", "once": ", just once"}[days]

    def _set_alarm(self, moment, days):
        self.settings.change(alarm=f"{moment:%H:%M}", alarm_days=days)
        self.settings.save()
        self.face.alarm_changed()
        return Reply(f"Alarm set for {self.alarm_words()}.", "determined", 0.5)

    def _alarm(self, t, said):
        if m := re.fullmatch(r"(?:snooze|(?:give me |just )?(?:five|ten|\d+) more minutes?|snooze (?:for )?(.+))", t):
            minutes = next((number(n) for n in re.findall(r"\d+|five|ten|fifteen|twenty", t)), 9)
            self.face.ring_in(min(max(minutes, 1), 120))
            return Reply(f"Okay, {spoken(min(max(minutes, 1), 120) * 60)} more.", "sleepy", 0.5)
        if re.fullmatch(r"(?:when|what time)(?:'s| is| will)? (?:my |the |your )?(?:next )?alarm(?: set for| going off| go off| set| ring)?|(?:do i have|is there) an alarm(?: set)?|what's my alarm", t):
            return Reply(f"It's set for {self.alarm_words()}." if self.settings.alarm else "There's no alarm set.", "neutral", 0.4)
        if self.face.snoozing and re.fullmatch(r"(?:stop|end|turn off|switch off) (?:the |my |your )?(?:alarm|ringing)", t):
            self.face.stop_alarm()
            return Reply("Okay, no more ringing.", "relieved", 0.4)
        if re.fullmatch(r"(?:cancel|delete|remove|clear|forget|stop|end|turn off|switch off) (?:my |the |all |that |your )*alarms?", t):
            had = self.settings.alarm or self.face.snoozing
            self.rocky.switches.flip("alarm", False)
            self.face.stop_alarm()
            return Reply("Your alarm is off." if had else "There's no alarm set.", "relieved", 0.4)
        m = re.fullmatch(r"(?:(?:set|make|create|start|add|change|move) (?:an? |the |my |another )?(?:new |daily |weekday |one time )?alarm(?: clock)?|wake me(?: up)?|get me up)(?: (?:for|to|at))?\b ?(.*)", t)
        if not m:
            return None
        return self._alarm_at(t, m[1]) or self._ask_alarm(t)

    def _ask_alarm(self, t):
        self._next(lambda more: self._alarm_at(t, more))
        return Reply("For what time?", "curious", 0.5)

    def _alarm_at(self, t, rest):
        whole = f"{t} {rest}"
        days = "weekdays" if re.search(r"\bweek ?days?\b|\bmonday (?:to|through) friday\b|\bwork ?days?\b", whole) else "daily" if re.search(r"\bevery ?day\b|\bdaily\b|\bevery (?:morning|night)\b|\beach day\b", whole) else ""
        rest = re.sub(r"\b(?:on |every |each )?(?:week ?days?|work ?days?|monday (?:to|through) friday)\b|\bevery ?day\b|\bdaily\b|\bevery\b|\bonce\b|\bjust\b", " ", rest).strip()
        moment, _ = self._find(rest, morning=True, bare=True)
        if not moment:
            return None
        now = self.box.wall().replace(tzinfo=None)
        if re.search(r"\b(?:in|from now)\b", rest) and moment - now < timedelta(hours=2):
            minutes = max(1, round((moment - now).total_seconds() / 60))
            self.face.ring_in(minutes)
            return Reply(f"Okay, I'll wake you in {spoken(minutes * 60)}.", "determined", 0.5)
        if moment - now > timedelta(hours=24):
            return Reply("My alarm only knows the next 24 hours, every day, or weekdays. I can set a reminder for that day instead.", "embarrassed", 0.5)
        return self._set_alarm(moment, days or "once")

    # --- reminders ------------------------------------------------------------------------------------------
    def _reminders(self, t, said):
        if not self.lists:
            return None
        if re.fullmatch(r"(?:what are|what's|list|read|show|tell me|do i have)(?: me)?(?: any| all)?(?: of)?(?: my| the)? reminders?(?: do i have| are there)?|what (?:are you|did i ask you to) remind(?:ing)? me(?: about| of)?", t):
            now = self.box.wall()
            found = [f"{r['text']}, {when.said(r['when'].astimezone(now.tzinfo), now)}" for r in self.lists.reminders]
            more = f". And {len(found) - 4} more" if len(found) > 4 else ""
            return Reply(f"{'. '.join(found[:4])}{more}." if found else "You have no reminders.", "neutral", 0.4)
        if m := re.fullmatch(r"(?:cancel|delete|remove|clear|forget) (?:(?:all )?(?:of )?(?:my |the )?reminders|(?:my |the )?(?:last )?reminder(?: (?:to|about|for) (.+))?|(?:my |the )?(.+?) reminder)", t):
            what = m[1] or m[2] or ""
            if what in ("last", "that", "this", ""):
                gone = self.lists.reminders[:]
                if len(gone) > 1 and "reminders" in t:
                    self.rocky.talker.skills.unsure = lambda: (self.lists.cancel(), Reply("All your reminders are gone.", "neutral", 0.4))[1]
                    return Reply(f"Delete all {len(gone)} reminders? Yes or no.", "worried", 0.5)
                if len(gone) > 1:
                    return Reply("Which one? Say, cancel the reminder about, and a word from it.", "curious", 0.5)
            gone = self.lists.cancel(what)
            return Reply(f"Cancelled: {listed(r['text'] for r in gone)}." if gone else "I don't have a reminder like that.", "relieved" if gone else "confused", 0.4)
        m = re.fullmatch(r"(?:remind me|(?:set|make|add|create) (?:a|another) reminder|(?:don't|do not) let me forget)\b ?(.*)", t)
        if not m:
            return None
        moment, about = self._find(m[1])
        about = self._what(about)
        if not about and not moment:
            self._next(lambda more: self._reminders(f"remind me to {self._what(more)}", more))
            return Reply("What should I remind you about?", "curious", 0.5)
        if not about:
            self._next(lambda more: self._remind(self._what(more), moment))
            return Reply("What should I say then?", "curious", 0.5)
        if not moment:
            self._next(lambda more: self._remind(about, self._find(more, bare=True)[0]))
            return Reply("When?", "curious", 0.5)
        return self._remind(about, moment)

    @staticmethod
    def _what(text):
        return re.sub(r"^(?:(?:to|about|that|of|for|on|at|and) )+|(?: (?:to|about|at|on|for|by|in|and))+$", "", text.strip()).strip()

    def _remind(self, about, moment):
        if not about or not moment:
            return None
        try:
            self.lists.remind(cap(about), self._moment(moment))
        except ValueError:
            return Reply("That time has already passed.", "confused", 0.4)
        return Reply(f"I'll remind you {when.said(moment, self.box.wall().replace(tzinfo=None))}: {about}.", "happy", 0.5)

    # --- the to-do list ----------------------------------------------------------------------------------------
    def _todos(self, t, said):
        if not self.lists:
            return None
        if m := re.fullmatch(rf"(?:add|put|write|stick) (.+?) (?:to|on|onto|in) (?:my |the |our )?(?:{LIST})", t):
            items = [m[1]]
            if re.search(r"shopping|grocer", t):            # the commas are only in what was really said
                whole = re.sub(r"^.*?\b(?:add|put|write|stick)\b|\b(?:to|on|onto|in)\b(?!.*\b(?:to|on|onto|in)\b).*$", "", said.lower()) if "," in said else m[1]
                items = [i for i in (re.sub(r"[^a-z0-9%' -]", "", i).strip() for i in re.split(r",(?: and)?| and ", whole)) if i]
            try:
                for item in items:
                    self.lists.add(cap(item))
            except ValueError as problem:
                return Reply(f"{cap(str(problem))}.", "worried", 0.4)
            return Reply(f"Added {listed(items)}.", "happy", 0.4)
        waiting = [i["text"] for i in self.lists.todos if not i["done"]]
        if re.fullmatch(rf"(?:what's|what is|read|show|tell me|show me|read me)(?: me)?(?: on| what's on)? (?:my |the |our )?(?:{LIST})|what do i (?:have|need) to do(?: today)?|what should i do next", t):
            if not waiting:
                return Reply("Your list is empty.", "relieved", 0.4)
            more = f", and {len(waiting) - 5} more" if len(waiting) > 5 else ""
            return Reply(f"You have {len(waiting)}: {listed(waiting) if not more else ', '.join(waiting[:5]) + more}.", "determined", 0.4,
                         screen=("todo", dict(items=[(i, False) for i in waiting[:3]])))
        if re.fullmatch(rf"(?:clear|empty|delete|erase|wipe) (?:my |the |our )?(?:whole |entire )?(?:{LIST})", t):
            self.rocky.talker.skills.unsure = lambda: (self.lists.clear(), Reply("Your list is empty.", "relieved", 0.4))[1]
            return Reply(f"Clear all {len(waiting)} from your list? Yes or no.", "worried", 0.5) if waiting else Reply("It's already empty.", "neutral", 0.3)
        m = re.fullmatch(rf"(?:tick|check|cross|mark|take|remove|delete)(?: off)? (.+?)(?: off| as done| done)?(?: (?:from|on|off|of) (?:my |the |our )?(?:{LIST}))?", t) if re.search(rf"\b(?:tick|check|cross) off\b|\boff\b|\bdone\b|\b(?:{LIST})$", t) else None
        m = m or re.fullmatch(r"i(?:'ve| have)?(?: just| already)? (?:finished|done|did|bought|got|completed) (?:the |my )?(.+)", t)
        if m and any(words(m[1]) and words(m[1]) <= words(i) for i in waiting):
            return Reply(f"Ticked off: {self.lists.finish(m[1])}.", "proud", 0.6)
        if m and re.search(rf"\b(?:{LIST})$", t):
            return Reply("I don't see that on your list.", "confused", 0.4)

    # --- the screen ---------------------------------------------------------------------------------------------
    def _screen(self, t, said):
        s, level = self.settings, None
        if m := re.fullmatch(r"(?:set |change |turn |put )?(?:the |your )?(?:screen )?brightness (?:up |down )?(?:to |at )?(.+?)(?: ?%| percent)?", when.digits(t)):
            level = int(m[1]) / 100 if m[1].isdigit() else {"full": 1, "max": 1, "maximum": 1, "half": .5, "low": .2, "minimum": .05, "up": s.brightness + .2, "down": s.brightness - .2}.get(m[1])
        elif re.fullmatch(r"(?:get |be |make (?:it|the screen|your face|yourself) |a (?:bit|little) )*brighter|turn (?:the |your )?brightness up|brighten(?: up| the screen)?", t):
            level = s.brightness + .2
        elif re.fullmatch(r"(?:get |be |make (?:it|the screen|your face|yourself) |a (?:bit|little) )*(?:dimmer|darker)|(?:dim|damn)(?: (?:the|your))?(?: screen| face| lights?| display)?(?: down)?|turn (?:the |your )?brightness down|(?:you're|it's|that's) too bright", t):
            level = s.brightness - .2
        if level is not None:
            s.change(brightness=round(min(1, max(.05, level)), 2))
            s.save()
            return Reply(f"Brightness {round(s.brightness * 100)} percent.", "neutral", 0.3)
        if m := re.fullmatch(r"(?:show(?: me)?|use|switch to|change to|go to|go back to|go into)(?: the| your| a| an)? (clock|time|face|normal|just your face|normal face|eyes|full(?: ?screen)?(?: clock)?|big clock|alarm clock|digital clock|analog clock|minimal clock)(?: mode| screen)?", t):
            what = m[1]
            style = next((w for w in ("digital", "analog", "minimal") if w in what), None)
            mode = "full_clock" if "full" in what or "big" in what else "alarm_clock" if "alarm" in what else "clock" if "clock" in what or what == "time" else "face"
            s.change(mode=mode, **({"clock_style": style} if style else {}))
            s.save()
            return Reply({"face": "Just me, then.", "clock": "Here's the clock.", "full_clock": "Here's the big clock.", "alarm_clock": "Alarm clock mode."}[mode], "happy", 0.3)
        if m := re.fullmatch(r"(?:set )?(?:my |your |the )?(?:bedtime|sleeping hours|quiet hours|sleep schedule) (?:is |to |at |for )*(?:from )?(.+?) (?:to|until|till) (.+)", t):
            a, b = self._find(m[1], bare=True)[0], self._find(m[2], morning=True, bare=True)[0]
            if a and b:
                if not re.search(r"\b[ap] ?m\b|midnight|noon|morning", m[1]) and 6 <= a.hour < 12:
                    a = a.replace(hour=a.hour + 12)
                s.change(sleep_from=f"{a:%H:%M}", sleep_to=f"{b:%H:%M}")
                s.save()
                return Reply(f"I'll sleep from {when.clock(a)} to {when.clock(b)}.", "sleepy", 0.5)
        m = re.fullmatch(r"(?:show me|make|do|give me|pull|put on)(?: me)? (?:an?|your|the) (.+?) face|(?:look|act|be|pretend to be) (?:really |very )?([a-z ]+)", t)
        if m:
            name = (m[1] or m[2]).replace(" ", "_")
            name = {"angry": "grumpy", "mad": "grumpy", "tired": "sleepy", "silly": "cheeky", "loving": "love", "in_love": "love", "shocked": "surprised", "winking": "wink",
                    "dizzy": "dizzy", "laugh": "laughing", "crying": "sad", "evil": "mischievous", "cute": "pleading", "scary": "suspicious", "smug": "proud"}.get(name, name)
            if name in FACES and name not in ("listening", "speaking", "processing", "costume_low", "red_error", "night", "night_rest", "sleeping", "resting", "attentive", "waking_up"):
                return Reply("Like this?" if name != "neutral" else "This is my normal face.", name, 0.6)

    # --- looking around --------------------------------------------------------------------------------------------
    def _look(self, t, said):
        tracker = self.rocky.tracker
        if re.fullmatch(r"(?:stop moving|freeze|hold still|stay still|don't move|emergency stop|stop your (?:head|motors))", t):
            self.looking = None
            tracker.halt()
            self.rocky.switches.save()
            return Reply("Stopped. My motors are off. Say, turn on the motors and following, to go again.", "surprised", 0.6)
        m = re.fullmatch(r"(?:look|turn(?: your head)?|face|move your head) (?:to )?(?:the |your )?(my )?(left|right|up|down|straight ahead|forward|ahead|to the front)(?: side)?(?: a (?:bit|little))?", t)
        if not m:
            return None
        if not tracker.head.powered and tracker.head.servos.real:
            return Reply("My motors are off. Say, turn on the motors, and I will.", "embarrassed", 0.4)
        pan, tilt = PARTS[m[2]]
        pan = -pan if m[1] else pan
        size = 0.5 if re.search(r"a (?:bit|little)$", t) else 1
        if tracker.following:
            tracker.follow(False)
            self.looking = tracker.clock() + 8
        elif self.looking is not None:
            self.looking = tracker.clock() + 8
        tracker.drive(pan * size, tilt * size)
        return Reply("Okay.", "curious", 0.3)

    def _see(self, t, said):
        tracker = self.rocky.tracker
        if not re.fullmatch(r"(?:(?:can|do) you )?see (?:me|anyone|anybody|someone|people)|what (?:can|do) you see|how many (?:people|faces|persons) (?:can|do) you see|who(?:'s| is) (?:there|here)|is (?:anyone|anybody|someone) there|am i there", t):
            return None
        if not tracker.watching:
            return Reply("My camera is off.", "sleepy", 0.4)
        if tracker.camera_problem:
            return Reply("My camera isn't working right now.", "worried", 0.5)
        n = tracker.count
        return Reply(f"I see {'you' if n == 1 else f'{n} people'}." if n else "I can't see anybody right now.", "happy" if n else "confused", 0.5)

    # --- time -------------------------------------------------------------------------------------------------------------
    def _stopwatch(self, t, said):
        if not re.search(r"\bstop ?watch\b", t) and not (self.began is not None and re.fullmatch(r"how long (?:has it been|was that|is it)", t)):
            return None
        now, running = self.rocky.tracker.clock(), self.began
        if re.search(r"\b(?:start|begin|restart|reset)\b", t):
            self.began = now
            return Reply("Go!", "determined", 0.5)
        if running is None:
            return Reply("The stopwatch isn't running. Say, start a stopwatch.", "confused", 0.3)
        if re.match(r"(?:stop|end|finish|cancel|turn off)\b", t):
            self.began = None
        return Reply(f"{cap(spoken(now - running))}.", "proud" if self.began is None else "neutral", 0.4)

    def _focus(self, t, said):
        skills = self.rocky.talker.skills
        if re.fullmatch(r"(?:stop|end|cancel|quit)(?: the| my)? (?:focus|pomodoro|focusing)(?: session| mode| time| timer)?", t):
            before = len(skills.timers)
            skills.timers = [x for x in skills.timers if x[1] != "focus"]
            return Reply("Focus time is over." if len(skills.timers) < before else "You weren't in a focus session.", "relieved", 0.4)
        m = re.fullmatch(r"(?:(?:start|begin|do|set|turn on)(?: an?| the| my)? |let's )?(?:(.+) )?(?:focus|pomodoro)(?: session| mode| time| timer)?(?: (?:for|of) (.+))?", t)
        if not m or (m[1] and not self._seconds(m[1])):
            return None
        seconds = self._seconds(m[1] or "") or self._seconds(m[2] or "") or 25 * 60
        skills.timers = [x for x in skills.timers if x[1] != "focus"] + [[skills.clock() + seconds, "focus", seconds]]
        return Reply(f"Focus for {spoken(seconds)}. I'll tell you when it's time for a break.", "determined", 0.6, screen=("focus", dict(label="FOCUS", seconds=seconds, total=seconds)))

    @staticmethod
    def _seconds(text):
        from rocky_voice.skills import length
        return length(text)

    # --- outside ----------------------------------------------------------------------------------------------------------------
    def _weather(self, t, said):
        if m := re.fullmatch(r"(?:my town is|my city is|i live in|set (?:my |the )?(?:town|city|location) to) (.+)", t):
            try:
                name = weather.set_town(m[1])
            except NotReady as problem:
                return Reply(str(problem), "confused", 0.4)
            self.box.weather = self.rocky.news.weather = weather.Weather()
            return Reply(f"Got it, {name.split(',')[0]}. Now I can tell you the weather.", "happy", 0.5)
        ask = re.fullmatch(r"(?:what's|what is|how's|how is|tell me|check)(?: the)? (?:weather|forecast|temperature)(?: like| going to be| be)*(?: outside)?(?: (today|tomorrow|outside|this week))?|(?:is it going to|will it|is it) (?:rain|raining|snow|snowing)(?:ing)?(?: (today|tomorrow|soon))?|do i need an? (?:umbrella|coat|jacket)(?: (today|tomorrow))?|how (?:hot|cold|warm) is it(?: outside| today)?", t)
        if not ask:
            return None
        if not self.rocky.switches.allowed("weather"):
            return Reply("The weather is turned off. Say, turn on the weather.", "neutral", 0.4)
        if not self.box.weather:
            return Reply("I don't know which town you're in yet. Say, my town is, and then its name.", "curious", 0.5)
        try:
            w, hours = self.box.weather.last()
        except NotReady as problem:
            return Reply(str(problem), "worried", 0.4)
        ahead = 1 if "tomorrow" in t else 0
        wanted = (self.box.wall() + timedelta(days=ahead)).strftime("%A")
        day = next((d for d in w["days"] if d["day"] == wanted), None)
        if not day:
            return Reply("My last weather report is too old, and I can't get a new one right now.", "worried", 0.4)
        old = f" That's from {spoken(max(1, round(hours)) * 3600)} ago, before I went offline." if hours else ""
        rain = f" There's a {day['rain_chance']} percent chance of rain." if day["rain_chance"] >= 20 else " Rain is unlikely."
        start = f"It's {w['now']} degrees and {w['sky'].lower()}. Today's" if not ahead and hours < 2 else f"{'Tomorrow' if ahead else 'Today'}: {day['sky'].lower()},"
        return Reply(f"{start} high is {day['high']}, low {day['low']}.{rain}{old}" if not ahead and hours < 2 else f"{start} between {day['low']} and {day['high']} degrees.{rain}{old}",
                     "worried" if day["rain_chance"] >= 60 else "happy", 0.4)

    def _plans(self, t, said):
        m = re.fullmatch(r"(?:what's|what is|what do i have|do i have anything|anything)(?: planned| going on| happening)?(?: on| in)?(?: my (?:calendar|schedule|agenda))?(?: (?:for )?(today|tomorrow))?|what are my plans(?: (?:for )?(today|tomorrow))?", t)
        if not m or not re.search(r"\b(?:calendar|schedule|agenda|plans|planned|do i have)\b", t) or not self.box.google or not self.rocky.switches.allowed("calendar"):
            return None
        now, news = self.box.wall(), self.rocky.news
        day = now.date() + timedelta(days="tomorrow" in t)
        old = ""
        try:
            first = max(now, datetime.combine(day, datetime.min.time(), now.tzinfo))
            found = [e for e in self.box.google.events(first, datetime.combine(day, datetime.min.time(), now.tzinfo) + timedelta(days=1)) if e["all_day"] or e["start"] >= now]
        except NotReady as problem:
            if not news.events_at:
                return Reply(str(problem), "worried", 0.4)
            found, old = news.plans(day), f" That's what I knew at {when.clock(news.events_at)}."
        name = "tomorrow" if "tomorrow" in t else "today"
        items = [e["title"] + ("" if e["all_day"] else f" at {when.clock(e['start'])}") for e in found]
        return Reply((f"{cap(name)}: {listed(items[:5])}{f', and {len(items) - 5} more' if len(items) > 5 else ''}." if items else f"Nothing planned {name}.") + old, "neutral", 0.4)

    # --- about itself -------------------------------------------------------------------------------------------------------------
    def _about(self, t, said):
        if re.fullmatch(r"(?:what can you do|help|what do you do|what are your (?:features|commands|skills))(?: offline| without (?:the )?internet)?", t):
            return Reply("I can follow you with my eyes, set alarms, timers and reminders, keep your lists, do sums and conversions, play sounds and games, and tell you the time anywhere. "
                         + ("Ask me anything else and I'll think about it. " if self.rocky.talker.reachable() else "Bigger questions have to wait until I can reach Claude. ")
                         + "You can turn almost any part of me on or off.", "proud", 0.5)
        if re.fullmatch(r"(?:how hot are you|what's your temperature|are you (?:hot|overheating|okay inside)|(?:give me a |run a )?(?:system )?(?:status|system)(?: report| check)?|how are your systems)", t):
            parts = ["I'm online" if net.up() and net.allowed else "I'm in offline mode" if not net.allowed else "I'm offline"]
            try:
                heat = int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000
                parts.append(f"my chip is at {heat:.0f} degrees celsius" + (", which is too hot" if heat > 80 else ""))
            except (OSError, ValueError):
                pass
            tracker = self.rocky.tracker
            parts.append("my camera is off" if not tracker.watching else "my camera isn't working" if tracker.camera_problem else "my camera is fine")
            parts.append(f"my motors are {'on' if tracker.head.powered else 'off'}")
            return Reply(cap(listed(parts)) + ".", "proud", 0.4)
