"""Things Rocky does by itself, free and offline. Anything it doesn't know goes to Claude."""
import copy
import random
import re
import time
from datetime import datetime, timedelta

from . import sounds
from .offline import PRIVATE, Offline
from .reply import Reply
from .store import PRIVATE as KEPT
from .understand import CLOCKS, NUMBER, digits, length, listed, number, reworded, spoken, words


def _about(seconds):
    """Without fussing over a second or two."""
    return spoken(round(seconds / 5) * 5 if seconds > 60 else seconds)


def tidy(said):
    """Small letters, no commas, and none of the "could you please" around the order itself."""
    text = re.sub(r"[^a-z0-9%' -]", " ", said.lower().replace("\u2019", "'"))
    text = re.sub(r"\bto-do\b", "to do", re.sub(r"\s+", " ", text)).strip()
    text = re.sub(r"^((please|okay|ok|hey|um|uh|well|so|can you|could you|will you|would you|i want you to|i need you to|i'd like you to) )+", "", text)
    text = re.sub(r"\b(turn|switch|shut) of\b", r"\1 off", text)          # a common way to mishear it
    return re.sub(r"( please| for me| now| thanks| thank you)+$", "", text)


class Skills(Offline):
    def __init__(self, memory, clock=time.monotonic, wall=datetime.now, rng=None, effects=None):
        self.memory, self.clock, self.wall, self.rng = memory, clock, wall, rng or random.Random()
        self.effects = effects
        self.timers = []                # [when, label, length]
        self.paused = []                # [seconds left, label, length]
        self.nudged = {}                # when each regular nudge last came
        self.before = None              # how things were before the last change, for "undo that"
        self.first = lambda text, said: None        # other things Rocky can do, tried before these
        self.then = None                # what the next thing you say is the answer to
        self.clock_sure = lambda: True
        self.allowed = lambda what: True            # is this part switched on?
        self.choices, self.put_back = dict, lambda old: None        # the settings and switches, for "undo that"
        self.unsure = None              # what to do if the next thing you say is "yes"

    # --- called by the robot --------------------------------------------------
    def due(self):
        """Timers that have just finished."""
        now = self.clock()
        done, self.timers = [t for t in self.timers if t[0] <= now], [t for t in self.timers if t[0] > now]
        done = [Reply(f"Your {t[1] + ' ' if t[1] else ''}timer is done!", "excited", 0.6, sound="timer_done") for t in done]
        return done + self.focus_due() + self.reminders_due()

    def answer(self, said):
        """A Reply, several of them, or None if this is one for Claude."""
        now, choices = self._everything(), self.choices()
        if re.fullmatch(r"\W*(undo|(undo|and do|un do|on do) (that|it)|cancel that|take that back|i didn't mean that)\W*", said.lower()):
            return self._undo()
        reply = self._answer(said)
        changed = {k: v for k, v in choices.items() if self.choices().get(k) != v}
        if getattr(reply, "do", "") == "wiped":
            self.before = None              # forgetting is for good
        elif changed or self._everything() != now:
            self.before = now, changed
        return reply

    def _everything(self):
        lists = (self.lists.todos, self.lists.reminders) if self.lists else ([], [])
        return copy.deepcopy((self.memory.data, self.timers, *lists))

    def _undo(self):
        if not self.before:
            return Reply("There's nothing to undo.", "confused", 0.4)
        ((memory, timers, todos, reminders), changed), self.before = self.before, None
        renamed = [memory["name"], *memory["nicknames"]] != self.memory.names
        self.memory.data, self.timers = memory, [t for t in timers if t[0] > self.clock()]
        self.memory.save()
        if self.lists:
            self.lists.put_back(todos, reminders)
        self.put_back(changed)
        return Reply("Okay, I undid that.", "relieved", 0.4, do="names" if renamed else "")

    def _answer(self, said):
        plain, said = said, reworded(said)
        text = tidy(said)
        text = "stop" if text == "top" else text            # how a quick "stop" is often heard
        waiting, self.unsure = self.unsure, None
        then, self.then = self.then, None
        if then:
            if re.fullmatch(r"(no|nope|never ?mind|cancel|forget it|nothing|stop)", text):
                return Reply("Okay, never mind.", "relieved", 0.3)
            if reply := then(text):
                return reply
        if waiting:
            if re.match(r"(yes|yeah|yep|sure|do it|go ahead|confirm)\b", text):
                return waiting()
            if re.match(r"(no|nope|nah|never ?mind|cancel|don't)\b", text):
                return Reply("Okay, I left it alone.", "relieved", 0.3)
        if reply := self._shortcuts(text, said.strip().rstrip(".!?")) or self.first(tidy(plain), plain) or (said != plain and self.first(text, said)):
            return reply
        # First match wins. A game only gets what nothing else understood.
        for skill in (self._stopwatch, self._play, self._night, self._power, self._work, self._alarm, self._timer, self._manner, self._fun,
                      self._sounds, self._time, self._volume, self._robotic, self._games, self._names, self._dates, self._keep, self._remind,
                      self._remember, self._screen, self._sky, self._choose, self._facts, self._about, self._playing):
            if reply := skill(text, said.strip().rstrip(".!?")):
                return reply
        return None

    # --- the skills -------------------------------------------------------------
    def _power(self, t, said):
        if re.fullmatch(r"(go (back )?to (sleep|bed)|good ?night|sleep|sleep time|take a nap)", t):
            return Reply("Good night.", "sleepy", 0.6, do="sleep")
        if re.fullmatch(r"(shut ?down|(shut|turn|power) (yourself )?(off|down)|power off)", t):
            return Reply("Shutting down. Wait ten seconds before you unplug me.", "sleepy", 0.6, do="shutdown")
        if re.fullmatch(r"(mute yourself|stop listening|mic(rophone)? off|(turn|switch) (off )?(the |your )?mic(rophone)?( off)?)", t):
            return Reply("Okay, I've stopped listening. Press the button when you want me.", "neutral", 0.4, do="mic_off")
        hush = re.fullmatch(r"(?:be|stay|keep) (?:quiet|silent)(?: for (.+))|(?:go (?:on )?|turn on |start )?(?:quiet|silent) (?:mode|time)(?: on)?(?: for (.+))?|mute your voice(?: for (.+))?", t)
        if hush:
            seconds = length(next((g for g in hush.groups() if g), "")) or 3600
            return Reply(f"Okay, I'll be quiet for {spoken(seconds)}. Alarms and timers still make noise.", "neutral", 0.3, do="hush", seconds=seconds)
        if re.fullmatch(r"(you can (talk|speak)|(talk|speak)|unmute( yourself| your voice)?|stop being quiet|(turn off |end |stop )?(quiet|silent) (mode|time)( off)?)( again)?", t):
            return Reply("I can talk again.", "happy", 0.4, do="unhush")
        if re.fullmatch(r"(stop|stop talking|be quiet|quiet|shush|never ?mind|that's all)", t):
            return Reply("", "neutral", 0.2, do="quiet")

    def _timer(self, t, said):
        if not re.search(r"\btimers?\b", t):
            if re.match(r"(how (long|much time) (is )?left|how much longer)$", t) and self.timers:
                t += " on the timer"
            else:
                return None
        label = re.search(r"\b(?:called|named|labell?ed) ([a-z ]+)$|\bfor (?:the |my )?([a-z ]+)$|\b(?:the|my|an?) ([a-z]+) timers?\b", t)
        label = next((g for g in label.groups() if g), "") if label else ""
        if length(label) or label.split(" ")[-1].rstrip("s") in CLOCKS or label in ("new", "last"):
            label = ""
        if more := re.fullmatch(r"(?:add|give me|put) (.+?) (?:more )?(?:to|on|onto) (?:the |my )?(?:[a-z]+ )?timer", t):
            chosen = [x for x in self.timers if x[1] == label] or self.timers
            if not chosen or not length(more[1]):
                return Reply("There's no timer running.", "confused", 0.3)
            last = chosen[-1]
            last[0], last[2] = last[0] + length(more[1]), last[2] + length(more[1])
            return Reply(f"Okay, {_about(last[0] - self.clock())} left.", "happy", 0.4)
        if re.search(r"\b(pause|hold)\b", t):
            if not self.timers:
                return Reply("There's no timer running.", "confused", 0.3)
            self.paused = [[x[0] - self.clock(), *x[1:]] for x in self.timers]
            self.timers = []
            return Reply("Paused. Say, resume the timer.", "neutral", 0.4)
        if re.search(r"\b(resume|res[iu]me?|continue|unpause|carry on)\b", t) and self.paused:
            self.timers, self.paused = self.timers + [[x[0] + self.clock(), *x[1:]] for x in self.paused], []
            return Reply(f"Okay, {_about(self.timers[-1][0] - self.clock())} left.", "happy", 0.4)
        if re.search(r"\b(cancel|stop|delete|clear|remove|end|turn off|switch off)\b", t):
            if self.paused and not self.timers:
                self.paused = []
                return Reply("Timer cancelled.", "neutral", 0.4)
            if not self.timers:
                return Reply("There's no timer running.", "confused", 0.3)
            chosen = [x for x in self.timers if x[1] == label] if label else self.timers
            if not chosen:
                return Reply(f"I don't have a {label} timer.", "confused", 0.4)
            if len(chosen) > 1 and not re.search(r"\b(all|every|timers)\b", t):
                return Reply("Which one? You have " + listed(f"a {x[1] or spoken(x[2])} timer" for x in chosen) + ".", "curious", 0.5)
            self.timers = [x for x in self.timers if x not in chosen]
            return Reply("Timer cancelled." if len(chosen) == 1 else "All timers cancelled.", "neutral", 0.4)
        if re.search(r"\b(left|remaining|longer|check|status|how long)\b", t):
            chosen = sorted(x for x in self.timers if not label or x[1] == label)
            if not chosen:
                return Reply("There's no timer running.", "neutral", 0.3)
            left = chosen[0][0] - self.clock()
            return Reply(listed(f"{spoken(x[0] - self.clock())} on the {x[1] + ' ' if x[1] else ''}timer" for x in chosen).capitalize() + ".",
                         "neutral", 0.4, screen=("timer", dict(label=chosen[0][1].capitalize() or "Timer", seconds=left, total=chosen[0][2])))
        if seconds := length(t):
            if seconds > 24 * 3600:
                return Reply("That's too long for me. I can do up to a day.", "worried", 0.4)
            self.timers.append([self.clock() + seconds, label, seconds])
            return Reply(f"Okay, {spoken(seconds)}{' for ' + label if label else ''}.", "happy", 0.4,
                         screen=("timer", dict(label=label.capitalize() or "Timer", seconds=seconds, total=seconds)))
        if re.search(r"\b(set|start|make|create)\b", t):
            return Reply("For how long? Say something like, set a timer for ten minutes.", "curious", 0.5)

    def _time(self, t, said):
        now = self.wall()
        if re.fullmatch(r"(what time is it|what's the time|what is the time|tell me the time|do you know what time it is|time is it)", t):
            sure = "" if self.clock_sure() else " But I lost power and couldn't check that online, so it may be wrong."
            return Reply(f"It's {now.hour % 12 or 12}:{now:%M %p}.{sure}", "neutral" if not sure else "worried", 0.4)
        if re.fullmatch(r"(what|what's|what is)( the)? (year|month)( is it| is this)?( now)?", t):
            return Reply(f"It's {now:%Y}." if "year" in t else f"It's {now:%B}.", "neutral", 0.4)
        if re.fullmatch(r"(what|what's|what is)( the)?( day| date)( is it| is)? (tomorrow|yesterday)('s date)?", t):
            day = now + timedelta(1 if "tomorrow" in t else -1)
            return Reply(f"{'Tomorrow is' if 'tomorrow' in t else 'Yesterday was'} {day:%A, %B} {day.day}.", "neutral", 0.4)
        if re.fullmatch(r"(what|what's|what is)( the)?( day| date)( is it| is today)?( today)?|what's today('s date)?|what is today('s date)?", t):
            return Reply(f"It's {now:%A, %B} {now.day}.", "neutral", 0.4)

    def _sounds(self, t, said):
        if re.fullmatch(r"(what|which) (sounds?|noises?)( effects?)? (can|do) you (make|play|have|know|do)", t):
            some = self.rng.sample(["a cat", "a drumroll", "a sad trombone", "a laser", "rain", "a fireplace", "a train", "an owl", "a giggle", "applause"], 4)
            return Reply(f"I have {len(sounds.SOUNDS)}. Try {listed(some)}.", "proud", 0.5)
        if re.fullmatch(r"(stop|turn off|end)( the| that)? (music|sounds?|noise|rain|fire(place)?|ocean|waves|forest|cafe|background)( sounds?| noise)?", t):
            return Reply("", "neutral", 0.2, do="quiet")
        ask = re.fullmatch(r"(play|make|do|give me|let me hear)(?: me)?(?: (?:an?|the|some|your|that))?(?: (sound|noise)s?(?: effects?)? (?:of|like)(?: an?| the| some)?)? (.+?)( sounds?| noises?)?( effects?)?(?: for (.+))?", t)
        if not ask:
            return None
        name = sounds.find(ask[3])
        if not name:
            return Reply("I don't have that sound yet.", "sad", 0.4) if ask[2] or ask[4] else None
        if not self.memory["sounds"]:
            return Reply("My sound effects are off. Say, turn on the sound effects.", "neutral", 0.4)
        if not self.effects or not self.effects.has(name):
            return Reply("My sound effects aren't installed yet.", "embarrassed", 0.4)
        if sounds.SOUNDS[name][0] == "Background":
            return Reply("Okay.", "happy", 0.3, do="background", sound=name, seconds=length(ask[6] or ""))
        return Reply("", "happy", 0.4, sound=name)

    def _volume(self, t, said):
        level = self.memory["volume"]
        if re.fullmatch(r"(what's|what is) (the|your) volume", t):
            return Reply(f"My volume is {level} percent.", "neutral", 0.3)
        exact = re.fullmatch(rf"(?:set |turn |change )?(?:the |your )?volume (?:up |down )?(?:to |at )?({NUMBER})(?: ?%| percent)?", t)
        if exact:
            level = number(exact[1])
        elif found := re.fullmatch(r"(?:set |turn )?(?:the |your )?volume (?:to |at |up to )?(?:the )?(max|maximum|full|half|min|minimum|lowest|low|medium|high)", t):
            level = {"ma": 100, "fu": 100, "ha": 50, "mi": 10, "lo": 30, "me": 50, "hi": 85}[found[1][:2]] if found[1] != "lowest" else 10
        elif re.fullmatch(r"(turn (the |your )?volume up|(turn |crank )?(the |your )?volume up|turn (it|yourself) up|(speak |talk |be )?louder|speak up)( a (bit|little))?", t):
            level += 15
        elif re.fullmatch(r"((turn )?(the |your )?volume down|turn (it|yourself) down|(speak |talk |be )?(quieter|softer))( a (bit|little))?", t):
            level -= 15
        else:
            return None
        self.memory["volume"] = level = min(100, max(10, level))
        return Reply(f"Volume {level} percent.", "neutral", 0.4)

    def _robotic(self, t, said):
        level = self.memory["robotic"]
        if re.fullmatch(r"(sound|be|talk|speak|make your voice) (a (bit|little) )?more (robotic|like a robot)", t):
            level += 0.2
        elif re.fullmatch(r"(sound|be|talk|speak|make your voice) (a (bit|little) )?(less (robotic|like a robot)|more (natural|human))", t):
            level -= 0.2
        elif re.fullmatch(r"(use (your )?|turn on (your |the )?)?robot(ic)? voice( on)?|(sound|talk|speak) like a robot", t):
            level = max(level, 0.4)
        elif re.fullmatch(r"(use (your )?)?(normal|natural|human) voice|(sound|talk|speak) (normal|normally|natural|naturally)|turn off (your |the )?robot(ic)? voice|robot(ic)? voice off", t):
            level = 0
        else:
            return None
        self.memory["robotic"] = level = round(min(1, max(0, level)), 1)
        return Reply("This is my natural voice." if not level else "This is as robotic as I get." if level == 1 else "How does this sound?", "curious", 0.5)

    def _games(self, t, said):
        if re.fullmatch(r"(flip|toss) (a|the) coin|heads or tails", t):
            side = self.rng.choice(["heads", "tails"])
            return Reply(f"It's {side}!", "excited", 0.6, screen=("coin", dict(side=side)), sound="coin")
        dice = re.fullmatch(rf"(?:roll|throw) (?:(an?|the|some|{NUMBER}|a couple of) )?(?:die|dice)", t)
        if dice:
            count = {"some": 2, "the": 1, None: 1, "a couple of": 2}.get(dice[1]) or number(dice[1])
            if not 1 <= count <= 6:
                return Reply("I can roll up to six dice.", "embarrassed", 0.4)
            rolls = [self.rng.randint(1, 6) for _ in range(count)]
            total = f", {sum(rolls)} in total" if count > 1 else ""
            return Reply(f"You rolled {listed(map(str, rolls))}{total}.", "excited", 0.6,
                         screen=("dice", dict(roll=rolls[0])) if count == 1 else (), sound="dice" if count == 1 else "dice_many")
        if sides := re.fullmatch(r"roll (?:a |an )?(?:d ?|dee )(\d+)|roll (?:a |an )?(\d+)[ -]sided (?:die|dice)", digits(t)):
            sides = int(sides[1] or sides[2])
            if 2 <= sides <= 1000:
                roll = self.rng.randint(1, sides)
                return Reply(f"You rolled {roll}{'!' if roll == sides else '.'}", "excited", 0.6, sound="dice")
        if re.fullmatch(r"(give me a )?yes or no|(just )?(say )?yes or no", t):
            return Reply(self.rng.choice(["Yes.", "No.", "Yes!", "No!"]), "mischievous", 0.5, sound="magic_ball")
        if re.fullmatch(r"(ask the |shake the )?(magic )?(8|eight) ball( .*)?|magic (8|eight) ball( .*)?", t):
            return Reply(self.rng.choice(["Yes, definitely.", "It looks good.", "Ask me again later.", "I wouldn't count on it.",
                                          "My circuits say no.", "Without a doubt."]), "mischievous", 0.5, sound="magic_ball")
        if re.fullmatch(r"(pick|choose|give me|think of) a (random )?number( (between|from) .*)?", t):
            ends = [number(n) for n in re.findall(rf"\b({NUMBER})\b", t.split("number", 1)[1])][:2]
            low, high = sorted(ends) if len(ends) == 2 else (1, 10)
            return Reply(f"I pick {self.rng.randint(low, high)}.", "mischievous", 0.5)

    def _names(self, t, said):
        m = self.memory
        if re.fullmatch(r"(what's|what is|what are|tell me) your (names?|nicknames?)( and nicknames)?|who are you", t):
            also = f" You also call me {listed(m['nicknames'])}." if m["nicknames"] else ""
            return Reply(f"I'm {m['name']}.{also}", "proud", 0.5)
        if re.fullmatch(r"(what's|what is|do you know) my name|who am i", t):
            return Reply(f"You're {m['you']}." if m["you"] else "You haven't told me yet. Say, my name is, and then your name.", "curious", 0.5)
        drop = re.fullmatch(r"(?:forget|remove|delete|drop) (?:the|your) (?:nick ?)?name (.+)|(?:stop answering to|you're not called) (.+)|(.+) is not your (?:nick ?)?name(?: anymore)?", t)
        if drop:
            name = next(g for g in drop.groups() if g)
            left = [n for n in m["nicknames"] if n.lower() != name]
            if len(left) == len(m["nicknames"]):
                return Reply(f"I don't have the nickname {name}." if name != m["name"].lower() else "That's my main name. You can say, change your name to, and a new one.", "confused", 0.4)
            m["nicknames"] = left
            return Reply(f"Okay, I'm not {name.title()} anymore.", "relieved", 0.4, do="names")
        main = re.fullmatch(r"(?:change your (?:main )?name to|your (?:new )?(?:main )?name is(?: now)?|rename yourself(?: to)?) (.+)", t)
        nick = re.fullmatch(r"(?:your (?:new |other )?nick ?name is(?: now)?|(?:add|learn) (?:the|a|your) (?:new )?nick ?name(?: of)?|(?:i'll|i will|i'm going to|i want to|let me) (?:also )?call you|you're also called|(?:also )?answer to) (.+)", t)
        if found := main or nick:
            name = found[1].strip().title()
            if not re.fullmatch(r"[A-Za-z]+( [A-Za-z]+){0,2}", name) or len(name) < 3 or len(name) > 24:
                return Reply("I need a name of one to three words, with at least three letters.", "confused", 0.4)
            if name in m.names and not main:
                return Reply(f"You already call me {name}.", "cheeky", 0.5)
            if main:
                m["nicknames"] = [n for n in m["nicknames"] if n != name]
                m["name"] = name
            else:
                m["nicknames"] = [*m["nicknames"], name]
            return Reply(f"I love it! You can say, wake up {name}.", "love", 0.7, do="names")
        me = re.fullmatch(r"(?:my name is|call me|you can call me) ([a-z' -]{2,30})", t)
        if me and len(me[1].split()) <= 3 and me[1].split()[0] not in ("a", "an", "when", "if", "later", "back", "not"):
            m["you"] = me[1].title()
            return Reply(f"Nice to meet you, {m['you']}.", "happy", 0.7)

    def _remember(self, t, said):
        m = self.memory
        keep = re.match(r"(?:.*?\b)?remember (?:that |this )?(.+)", said, re.I) if re.match(r"(please )?remember\b", t) else None
        if keep and not re.match(r"remember (when|how|what|the time)\b", t):
            fact = keep[1].strip()[:200]
            if fact.lower() not in [f.lower() for f in m["facts"]]:
                if len(m["facts"]) >= 60:
                    return Reply("My memory is full. Ask me to forget something first.", "worried", 0.5)
                m["facts"] = [*m["facts"], fact]
            return Reply("Got it, I'll remember that.", "happy", 0.5)
        if re.fullmatch(r"what do you (know|remember)( about me)?|what have i told you|what's in your memory", t):
            if m["guest"]:
                return PRIVATE
            known = ([f"your name is {m['you']}"] if m["you"] else []) + m["facts"]
            also = [f"{len(m[k])} {k if len(m[k]) != 1 else k[:-1]}" for k in KEPT if m[k] and k not in ("later", "nudges")]
            also = f" I also keep {listed(also)}." if also else ""
            if not known:
                if also:
                    return Reply(also.strip(), "thinking", 0.4)
                return Reply("Nothing yet. Say, remember that, and then anything you like.", "shy", 0.4)
            more = f" And {len(known) - 6} more things." if len(known) > 6 else ""
            return Reply("You told me: " + ". ".join(known[-6:]) + "." + more + also, "thinking", 0.4)
        lose = re.fullmatch(r"forget (?:about |that )?(.+)", t)
        if not lose or lose[1] in ("it", "about it"):
            return None
        if re.fullmatch(r"(everything|all)( (about|you know about|that you know about) me)?|everything you know", lose[1]):
            self.unsure = self._wipe
            return Reply("Forget everything about you? That includes your notes, lists, reminders and dates. Say yes or no.", "worried", 0.6)
        if lose[1] == "my name":
            m["you"] = ""
            return Reply("Okay, I forgot your name.", "neutral", 0.4, do="wiped")
        wanted = words(lose[1])
        gone = [f for f in m["facts"] if wanted and wanted <= words(f)]
        if not gone:
            for kind in ("dates", "places"):
                if near := [k for k in m[kind] if wanted and wanted <= words(k)]:
                    m[kind] = {k: v for k, v in m[kind].items() if k not in near}
                    return Reply("Okay, I forgot that.", "neutral", 0.4, do="wiped")
            return Reply("I don't have anything like that saved.", "confused", 0.4)
        if len(gone) > 1:
            self.unsure = lambda: self._drop(gone)
            return Reply(f"That matches {len(gone)} things: {'. '.join(gone[:4])}. Forget them all?", "curious", 0.5)
        return self._drop(gone)

    def _drop(self, gone):
        self.memory["facts"] = [f for f in self.memory["facts"] if f not in gone]
        return Reply("Okay, I forgot that.", "neutral", 0.4, do="wiped")

    def _wipe(self):
        self.memory.data.update(you="", facts=[], born=0, **{k: type(v)() for k, v in KEPT.items()})
        self.memory.save()
        if self.lists:
            self.lists.clear()
            self.lists.cancel()
        return Reply("Done. I've forgotten everything about you, but I kept my own names.", "neutral", 0.5, do="wiped")
