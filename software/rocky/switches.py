"""Everything that can be turned on and off, by voice, from the page, or by Claude when a sentence was too loose.

Choices are remembered over a restart, so a camera you switched off stays off. The motors are the exception:
they always start off.
"""
import difflib
import re
from dataclasses import dataclass
from typing import Callable

from rocky_helpers import keep
from rocky_voice.net import net
from rocky_voice.reply import Reply
from rocky_voice.robot import MIC_OFF
from rocky_voice.skills import length, listed, spoken

FILE = "switches.json"
ON = r"(?:turn|switch|put|power|set) on|enable|activate|start|resume|unpause|unmute|bring back"
OFF = r"(?:turn|switch|put|power|set) off|disable|deactivate|stop|pause|mute|kill|shut off"


@dataclass
class Switch:
    name: str                               # how Rocky says it
    words: str                              # everything you might call it, split by |
    get: Callable
    set: Callable
    careful: bool = False                   # Claude has to ask you before turning it on
    kept: bool = True                       # remembered over a restart
    are: bool = False                       # "motors are off", not "is off"
    ready: Callable = lambda: ""            # why it can't be used, if it can't


def _of(thing, name):
    return lambda: getattr(thing, name), lambda on: setattr(thing, name, on)


class Switches:
    def __init__(self, rocky):
        self.rocky, self.all = rocky, {}
        r, t, face = rocky, rocky.tracker, rocky.tracker.face
        settings, box = face.settings, rocky.toolbox
        self.off = set()                    # things that are simply skipped while they're off
        self.later = {}                     # name: (when, on)
        self.last, self.before = "", []
        saved = keep.read(FILE, {})
        self.memory = {k: v for k, v in saved.get("memory", {}).items()} if isinstance(saved.get("memory"), dict) else {}

        def add(name, words, get, set, **more):
            self.all[name] = Switch(name, f"{name}|{words}", get, set, **more)

        def plain(name, words, **more):
            add(name, words, lambda: name not in self.off, lambda on: self.off.discard(name) if on else self.off.add(name), **more)

        def setting(name, words, wanted, empty, fallback, **more):
            """Something in the clock's settings that is on whenever it isn't empty."""
            def change(on):
                if not on and getattr(settings, wanted[0]):
                    self.memory[name] = [getattr(settings, w) for w in wanted]
                values = (self.memory.get(name) or fallback) if on else [empty] * len(wanted)
                try:
                    settings.change(**dict(zip(wanted, values)))
                except ValueError:
                    settings.change(**dict(zip(wanted, fallback)))
                settings.save()
            add(name, words, lambda: bool(getattr(settings, wanted[0])), change, kept=False, **more)

        add("camera", "webcam|eyes|your eyes|vision|video|sight", *(lambda: t.watching, t.watch), careful=True)
        add("following", "tracking|face tracking|person tracking|head tracking|follow me|following me|tracking me|watching me|looking at me|follow", lambda: t.following, t.follow)
        add("motors", "motor|servos|servo|movement|head movement|moving|motion|wheels", lambda: t.head.powered, t.motors, careful=True, kept=False, are=True)
        add("voice", "speech|talking|speaking|your voice|sound|audio|speaker", lambda: not r.talker.quiet(), r.talker.hush_until_told)
        add("sound effects", "sound effect|little noises|noises|chirps|beeps|chirping|beeping|effects", lambda: r.talker.memory["sounds"],
            lambda on: r.talker.memory.__setitem__("sounds", on), are=True, kept=False)
        add("feelings", "emotions|emotion|feeling|moods|mood|personality", *_of(r.mind, "on"), are=True)
        add("microphone", "mic|mike|ears|your ears|hearing|listening", lambda: r.talker.state != MIC_OFF, lambda on: r.talker.press("m"), careful=True, kept=False,
            ready=lambda: "" if r.talker.aloud else "I'm not using a microphone. You're typing to me.")
        plain("news", "notifications|notification|announcements|alerts|updates|interruptions")
        plain("morning briefing", "briefing|good morning message|morning report|morning update")
        plain("dozing", "auto sleep|automatic sleep|falling asleep|napping|dozing off")
        setting("screen", "display|picture|face|backlight", ["brightness"], 0.0, [1.0])
        setting("bedtime", "sleep schedule|night mode|bed time|sleeping hours", ["sleep_from", "sleep_to"], "", ["22:30", "07:00"])
        setting("alarm", "alarm clock|wake up alarm|my alarm|alarms", ["alarm"], "", None,
                ready=lambda: "" if settings.alarm or self.memory.get("alarm") else "There's no alarm yet. Say, set an alarm for seven.")

        def mode(name, words, kind):
            def change(on):
                settings.change(mode=kind if on else "face")
                settings.save()
            add(name, words, lambda: settings.mode == kind, change, kept=False)
        mode("clock", "small clock|the time", "clock")
        mode("full clock", "full screen clock|big clock|fullscreen clock|full screen mode|fullscreen mode|full screen", "full_clock")
        mode("alarm clock mode", "alarm clock screen|alarm mode|bedside clock|bedside mode", "alarm_clock")
        add("internet", "online|cloud|online mode|wifi|wi-fi|going online|internet access|the web", lambda: net.allowed, net.allow, careful=True)
        for name, words, there in (("web search", "searching|searching the web|online search|looking things up|web searches", lambda: ""),
                                   ("email", "mail|gmail|emails|email access", lambda: "" if box.google else "Your email isn't connected yet."),
                                   ("calendar", "my calendar|google calendar|calendar access", lambda: "" if box.google else "Your calendar isn't connected yet."),
                                   ("weather", "weather reports|rain warnings|forecast", lambda: "" if box.weather else "I don't know which town you're in yet. Say, my town is, and its name.")):
            plain(name, words, ready=there)
        box.off = lambda what: what in self.off
        self.names = {w: s for s in self.all.values() for w in s.words.split("|")}
        for name, on in saved.get("on", {}).items() if isinstance(saved.get("on"), dict) else ():
            s = self.all.get(name)
            if s and s.kept and isinstance(on, bool) and on != s.get():
                s.set(on)

    # --- using them -----------------------------------------------------------------------------
    def flip(self, name, on, seconds=0):
        s = self.all[name]
        with self.rocky.tracker.lock:
            s.set(on)
        self.later.pop(name, None)
        if seconds:
            self.later[name] = (self.rocky.tracker.clock() + seconds, not on)
        self.last = name
        self.save()

    def save(self):
        keep.write(FILE, dict(on={s.name: self.later[s.name][1] if s.name in self.later else s.get() for s in self.all.values() if s.kept}, memory=self.memory))

    def tick(self):
        """Undo the ones that were only for a while."""
        for name, (when, on) in list(self.later.items()):
            if self.rocky.tracker.clock() >= when:
                self.flip(name, on)
                self.rocky.tracker.note(f"{name.capitalize()} back {'on' if on else 'off'}")

    def report(self):
        return [dict(name=s.name, on=bool(s.get())) for s in self.all.values() if not s.ready()]

    def allowed(self, name):
        return name not in self.off

    # --- understanding ------------------------------------------------------------------------------
    def find(self, words):
        words = re.sub(r"^(?:(?:the|your|my|all|of|any|rocky's|that|those|these) )+", "", words.strip())
        words = re.sub(r" (?:again|completely|please|back|right now)$", "", words)
        if words in ("it", "that", "them", "this") and self.last:
            return self.all[self.last]
        if s := self.names.get(words) or self.names.get("your " + words):
            return s
        # A word that was slightly misheard, such as "camra". Short ones are too easy to mix up.
        near = difflib.get_close_matches(words, [n for n in self.names if len(n) > 5], 1, 0.84) if len(words) > 4 else []
        return self.names[near[0]] if near else None

    def order(self, t):
        """(on or off, the things named, for how long) or None."""
        seconds = 0
        if m := re.search(r" for (?!me\b)(.+)$", t):
            seconds = length(m[1])
            t = t[:m.start()] if seconds else t
        t = re.sub(r"\b(turn|switch|put|power|set) (.+?) (?:back )?(on|off)(?: again)?$", r"\1 \3 \2", t)
        t = re.sub(r"\b(turn|switch|put|power|set) back (on|off)\b", r"\1 \2", t)
        if m := re.fullmatch(rf"({ON}) (.+)", t):
            on = True
        elif m := re.fullmatch(rf"({OFF}) (.+)", t):
            on = False
        elif m := re.fullmatch(r"()(.+?) (on|off)", t):
            on = m[3] == "on"
        else:
            return None
        parts = [p for p in re.split(r",| and (?:the |your |my )?| as well as ", m[2]) if p.strip()]
        found = [self.names[m[2]]] if m[2] in self.names else [self.find(p) for p in parts]
        return (on, found, seconds) if all(found) and len(found) <= 6 else None

    def answer(self, t):
        """A Reply for a sentence about switches, or None."""
        if re.fullmatch(r"(?:stop|end|turn off|switch off) (?:the |my |your )?(?:alarm|ringing)|stop talking|stop moving|(?:start|stop|pause|cancel) .*\b(?:timer|stop ?watch|focus.*|session)|stop (?:the |that )?(?:sound|sounds|noise|noises)", t):
            return None                     # about right now, not from now on
        t = {"follow me": "turn on following", "look at me": "turn on following", "watch me": "turn on following", "stop looking at me": "turn off following",
             "don't follow me": "turn off following", "don't look at me": "turn off following", "stop watching": "turn off camera", "close your eyes": "turn off camera",
             "open your eyes": "turn on camera", "go offline": "turn off internet", "offline mode": "turn off internet", "work offline": "turn off internet",
             "go online": "turn on internet", "do online": "turn on internet", "come back online": "turn on internet", "turn on offline mode": "turn off internet", "turn off offline mode": "turn on internet",
             "stop talking to me": "turn off voice", "privacy mode": "turn off camera and internet", "turn on privacy mode": "turn off camera and internet",
             "turn off privacy mode": "turn on camera and internet", "do not disturb": "turn off news", "don't disturb me": "turn off news", "turn on do not disturb": "turn off news",
             "turn off do not disturb": "turn on news"}.get(t, t)
        if re.fullmatch(r"(turn|switch) (everything|it all|all of it) off|(turn|switch) off (everything|it all|all of it)", t):
            self.rocky.talker.skills.unsure = self._everything_off
            return Reply("Turn off the camera, motors, screen, sound effects and news? I'll still listen for you. Yes or no.", "curious", 0.5)
        if re.fullmatch(r"(turn|switch) (everything|it all|all of it) (back )?on( again)?|(turn|switch) (back )?on (everything|it all|all of it)( again)?", t):
            return self._everything_on()
        if re.fullmatch(r"(what|which)( things| switches| features| parts)? (can|could) (you|i|we) (turn|switch)( on| off)*( and| or)?( on| off)?|(list|what are)( all)? your (switches|settings)", t):
            return Reply(f"You can turn these on and off: {listed(s.name for s in self.all.values() if not s.ready())}. And the microphone.", "proud", 0.4)
        if re.fullmatch(r"what('s| is)( turned| switched)? off|what have i turned off|is anything( turned)? off", t):
            quiet = [s.name for s in self.all.values() if not s.get() and not s.ready() and s.name not in ("bedtime", "clock", "full clock", "alarm clock mode")]
            return Reply(f"These are off: {listed(quiet)}." if quiet else "Nothing. Everything is on.", "neutral", 0.4)
        if m := re.fullmatch(r"(?:is|are) (.+?) (?:still )?(?:turned |switched )?(on|off|working|running|enabled|disabled)", t) or re.fullmatch(r"(?:are you|is it) (following me|watching me|tracking me|online)()", t):
            if s := self.find(m[1]):
                self.last = s.name
                if s.name == "internet" and net.allowed:
                    return Reply("Yes, I'm online." if net.up() else "The internet is allowed, but I can't reach it right now.", "neutral", 0.4)
                on = s.get()
                left = f" for another {spoken(max(60, round((self.later[s.name][0] - self.rocky.tracker.clock()) / 60) * 60))}" if s.name in self.later else ""
                return Reply(s.ready() or f"{'Yes' if on == (m[2] not in ('off', 'disabled')) else 'No'}, {s.name} {'are' if s.are else 'is'} {'on' if on else 'off'}{left}.", "neutral", 0.4)
            return None
        order = self.order(t)
        if not order:
            return None
        on, things, seconds = order
        background = self.rocky.talker.background
        if background and not on and [s.name for s in things] == ["voice"] and re.search(r"\b(sound|audio)\b", t):
            return None                     # "stop the sound" means the rain that's playing
        return self.change(things, on, seconds)

    def change(self, things, on, seconds=0):
        blocked = next((s.ready() for s in things if s.ready()), "")
        if blocked:
            return Reply(blocked, "confused", 0.4)
        already = [s for s in things if bool(s.get()) == on]
        if len(already) == len(things) and not seconds:
            self.last = things[-1].name
            return Reply(f"{self._names(things)} {self._are(things)} already {'on' if on else 'off'}.", "neutral", 0.3)
        for s in things:
            self.flip(s.name, on, seconds)
        words = f"{self._names(things)} {self._are(things)} {'on' if on else 'off'}{' for ' + spoken(seconds) if seconds else ''}."
        names = {s.name for s in things}
        if on and "following" in names and self.rocky.tracker.head.servos.real and not self.rocky.tracker.head.powered:
            words += " My motors are off, so only my eyes will move."
        if on and "following" in names and not self.rocky.tracker.watching:
            words += " But my camera is off, so I can't see you."
        if not on and "internet" in names:
            words += " Nothing leaves me now. I can still do timers, reminders, lists and sums."
        if not on and "voice" in names:
            words += " I'll still listen, and show my answers. Alarms and timers still make noise."
        if not on and "microphone" in names:
            words += " To turn it back on, hold the spot on my head for a second, or use the page."
        if on and "alarm" in names:
            words = f"Okay, your alarm is on: {self.rocky.chores.alarm_words()}."
        return Reply(words, "sleepy" if not on and "screen" in names else "happy" if on else "neutral", 0.4, loud="voice" in names)

    @staticmethod
    def _names(things):
        text = listed(s.name for s in things)
        return text[0].upper() + text[1:]

    @staticmethod
    def _are(things):
        return "are" if len(things) > 1 or things[0].are else "is"

    def _everything_off(self):
        self.before = [n for n in ("camera", "motors", "sound effects", "news", "screen") if self.all[n].get()]
        self.memory["everything"] = [n for n in self.before if n != "motors"]
        for name in self.before:
            self.flip(name, False)
        return Reply("Done. Say, turn everything back on, when you want me.", "sleepy", 0.5)

    def _everything_on(self):
        restored = bool(self.before)
        names = self.before or self.memory.pop("everything", None) or [n for n in ("camera", "following", "voice", "sound effects", "feelings", "news", "screen", "internet")]
        names = [n for n in names if n in self.all and not self.all[n].get()]
        for name in names:
            self.flip(name, True)
        self.before = []
        self.memory.pop("everything", None)
        self.save()
        extra = "" if self.all["motors"].get() or not self.rocky.tracker.head.servos.real else " My motors are still off. Say, turn on the motors, when my head is clear to move."
        return Reply(("Everything is back how it was." if names and restored else "Everything is back on." if names else "Everything was already on.") + extra, "excited", 0.6)
