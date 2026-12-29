"""Everything Rocky can do without Claude or the internet, beyond the basics in skills.py."""
import re
import socket
from datetime import date, datetime, timedelta
from difflib import SequenceMatcher, get_close_matches
from zoneinfo import ZoneInfo, available_timezones

from . import knowledge, understand
from .reply import Reply
from .understand import clock_name, day_name, length, listed, say, spoken, words

COMMAND = r"(?:turn|set|play|go|say|start|stop|be|make|tell|roll|flip|show|remind|give|read|dim|whisper|sound|talk|sing|cancel|add|focus|what's|good night|mic off)"
THINGS = ("keys key wallet purse phone glasses sunglasses charger passport remote headphones earbuds bag backpack umbrella watch ring laptop tablet camera notebook "
          "book pen scissors tape torch flashlight medicine batteries battery hat gloves coat jacket shoes licence license card ticket tickets usb drive cable").split()
HARM = re.compile(r"\b(kill myself|killing myself|suicid\w*|end my life|end it all|want to die|don't want to (live|be alive)|hurt(ing)? myself|harm(ing)? myself|self harm)\b")
HELP = Reply("I'm really glad you told me, and I'm worried about you. Please talk to someone right now, like a person you trust or a crisis line. In the United States "
             "you can call or text 988. If you're in danger, call your emergency number.", "worried", 0.6)
PRIVATE = Reply("I keep that private while you have company. Say, guest mode off, when it's just us.", "wink", 0.4)
ONLINE = "I need the internet for that one."
NO_KEY = "I need Claude for that one, and its key isn't set up yet."


def alike(a, b):
    return SequenceMatcher(None, a, b).ratio()


def bare(text):
    return re.sub(r"^(an?|the|my|it's|its|is it|i think|it is) ", "", re.sub(r"[^a-z0-9 ]", "", understand.digits(text.lower())).strip())


# --- games: each one listens until it's over ------------------------------------------------------
class Questions:
    """Trivia, riddles and sums."""
    def __init__(self, rng, kind, count):
        self.kind, self.right, self.asked = kind, 0, 0
        if kind == "maths":
            self.left = [self._sum(rng) for _ in range(count)]
        else:
            self.left = rng.sample(knowledge.rows(knowledge.TRIVIA if kind == "trivia" else knowledge.RIDDLES), count)
        self.count = count

    @staticmethod
    def _sum(rng):
        a, b = rng.randint(2, 12), rng.randint(2, 12)
        return rng.choice([[f"What's {a} times {b}?", str(a * b)], [f"What's {a * 5 + b} plus {b * 3}?", str(a * 5 + b * 4)], [f"What's {a * 6 + b} minus {b}?", str(a * 6)]])

    def ask(self, before="", sound=""):
        self.now = self.left.pop()
        question = self.now[0]
        return Reply(f"{before} {question}".strip(), "curious", 0.5, screen=("trivia", dict(question=question)) if len(question) < 55 else (), sound=sound)

    def hear(self, text, said):
        answers = [bare(a) for a in (self.now[2] if len(self.now) > 2 else self.now[1]).split(",")] + [bare(self.now[1])]
        guess = bare(text)
        right = any(re.search(rf"\b{re.escape(a)}\b", guess) or (len(a) > 3 and alike(a, guess) > 0.8) for a in answers)
        self.asked += 1
        self.right += right
        result = "Correct!" if right else f"Not quite. The answer is: {self.now[1]}."
        if self.left:
            return self.ask(result, "correct" if right else "wrong"), False
        if self.count == 1:
            return Reply(result, "excited" if right else "cheeky", 0.6, sound="correct" if right else "wrong"), True
        good = self.right * 2 > self.count
        return Reply(f"{result} That's {self.right} out of {self.count}. {'Well played!' if good else 'We can always play again.'}", "proud" if good else "cheeky", 0.6,
                     sound="win" if good else "lose"), True


class Guess:
    """You guess Rocky's number."""
    def __init__(self, rng):
        self.number, self.tries = rng.randint(1, 100), 0

    def hear(self, text, said):
        found = re.search(r"\d+", understand.digits(text))
        if not found:
            return Reply("Say a number from 1 to 100, or stop.", "curious", 0.4), False
        guess, self.tries = int(found[0]), self.tries + 1
        if guess == self.number:
            return Reply(f"Yes, {guess}! You got it in {self.tries} {'try' if self.tries == 1 else 'tries'}.", "excited", 0.7, sound="win"), True
        return Reply("Higher." if guess < self.number else "Lower.", "mischievous", 0.4, sound="point"), False


class Hands:
    """Rock, paper, scissors."""
    BEATS = {"rock": "scissors", "paper": "rock", "scissors": "paper"}

    def __init__(self, rng):
        self.rng = rng

    def hear(self, text, said):
        yours = next((h for h in self.BEATS if h[:-1] in text), None)
        if not yours:
            return Reply("Say rock, paper or scissors.", "curious", 0.4), False
        mine = self.rng.choice(list(self.BEATS))
        end, feeling, sound = (("It's a tie.", "surprised", "point") if mine == yours else ("I win!", "cheeky", "win") if self.BEATS[mine] == yours else ("You win!", "sad", "lose"))
        return Reply(f"I had {mine}. {end}", feeling, 0.5, screen=("rock_paper_scissors", dict(choice=mine)), sound=sound), True


class Simon:
    """A memory game: the list of colours keeps growing."""
    def __init__(self, rng):
        self.rng, self.list = rng, []

    def ask(self, before="", sound=""):
        self.list.append(self.rng.choice(["red", "blue", "green", "yellow"]))
        return Reply(f"{before} {', '.join(self.list)}.".strip().capitalize(), "curious", 0.5, sound=sound)

    def hear(self, text, said):
        if re.findall(r"red|blue|green|yellow", text) == self.list:
            if len(self.list) == 10:
                return Reply("All ten! Your memory is better than mine.", "mind_blown", 0.7, sound="jackpot"), True
            return self.ask("Yes. Next:", "point"), False
        return Reply(f"Oh no, it was {', '.join(self.list)}. You remembered {len(self.list) - 1}.", "cheeky", 0.5, sound="wrong"), True


class Vent:
    """Mostly listens."""
    OVER = re.compile(r"\b(that's (all|it)|i'm done|i feel better|thanks|thank you)\b")

    def __init__(self, rng):
        self.rng = rng

    def hear(self, text, said):
        if self.OVER.search(text):
            return Reply("Thank you for telling me. I'm on your side.", "love", 0.5), True
        return Reply(self.rng.choice(["Mm hm.", "I hear you.", "That sounds hard.", "Go on, I'm listening.", "That would bother me too.", "Oh no."]), self.rng.choice(["sad", "worried", "love"]), 0.3), False


# --- everything else --------------------------------------------------------------------------------
class Offline:
    """Mixed into Skills. `lists`, `weather` and `body` come from the whole program, when it's running."""
    lists = weather = briefing = None
    tells = False                       # say reminders itself. The whole program does that with a card
    body = None                         # body(f) runs f(face) safely
    game = None
    last_fun = ""
    focus = watch = None
    running = False                     # carrying out a shortcut

    def _raw(self, said):
        """Lower case, but keeps 3.5, 4:30 and commas."""
        t = re.sub(r"\s+", " ", said.lower().replace("\u2019", "'")).strip(" .!?,")
        return re.sub(r"^((please|okay|ok|hey|um|uh|well|so|can you|could you|will you|would you),? )+|( please| for me| thanks| thank you)+$", "", t)

    def _today(self):
        return self.wall().date()

    def _one(self, rows):
        """A random one, without the same ones coming back straight away."""
        self.told = getattr(self, "told", [])
        fresh = [r for r in rows if r not in self.told] or rows
        pick = self.rng.choice(fresh)
        self.told = (self.told + [pick])[-30:]
        return pick

    # --- games ---
    def _play(self, t, said):
        if self.game and self.clock() - self.game_at > 180:
            self.game = None
        if self.game:
            if isinstance(self.game, Vent) and Vent.OVER.search(t):
                return self._playing(t, said)
            if re.fullmatch(r"(stop|quit|end|cancel|exit|leave)( (the )?(game|quiz|trivia|playing|it))?|(i )?give up|i don't want to play( anymore)?|that's enough|never ?mind", t):
                game, self.game = self.game, None
                answer = f" The answer was: {game.now[1]}." if isinstance(game, Questions) else f" It was {game.number}." if isinstance(game, Guess) else ""
                return Reply(f"Okay, we'll stop.{answer}", "neutral", 0.3)
        start = None
        if re.fullmatch(r"(let's |lets |i want to )?(play )?(some |a )?(trivia|quiz)( game| quiz)?|(give me a |start a )?(quiz|trivia)( me)?|quiz me", t):
            self.game = Questions(self.rng, "trivia", 5)
            start = self.game.ask("Five questions. Here's the first.", "game_start")
        elif re.fullmatch(r"(quiz me on|test me on|let's do|practi[sc]e|do) (my )?(maths?|times tables|sums|multiplication|mental maths?)|maths? (quiz|game)", t):
            self.game = Questions(self.rng, "maths", 5)
            start = self.game.ask("Five sums.", "game_start")
        elif re.fullmatch(r"(tell me|give me|do you know|ask me|let's do)? ?(a|another|some)? ?riddles?", t):
            self.game = Questions(self.rng, "riddle", 1)
            start = self.game.ask("", "hint")
        elif re.fullmatch(r"(let me |let's play |i want to )?guess (your|a|the|my) number|(play )?(the )?number guessing( game)?|think of a number( and i'll guess( it)?)?", t):
            self.game = Guess(self.rng)
            start = Reply("I've picked a number from 1 to 100. What's your guess?", "mischievous", 0.5, sound="game_start")
        elif re.fullmatch(r"(let's |lets )?(play )?rock,? paper,? scissors", t):
            self.game = Hands(self.rng)
            start = Reply("Ready? Say rock, paper or scissors.", "excited", 0.5, sound="rock_paper_scissors")
        elif re.fullmatch(r"(let's |lets )?(play )?(a |the )?(memory game|simon( says)?)", t):
            self.game = Simon(self.rng)
            start = self.game.ask("Repeat the colours after me.", "game_start")
        elif re.fullmatch(r"(let me|i (need|want) to) vent|(can i|just) (vent|listen)( to me)?", t):
            self.game = Vent(self.rng)
            start = Reply("I'm listening. Say, that's all, when you're finished.", "love", 0.4)
        if start:
            self.game_at = self.clock()
        return start

    def _playing(self, t, said):
        """What nothing else understood is your next move."""
        if not self.game:
            return None
        if HARM.search(t):
            return HELP
        if not isinstance(self.game, Vent) and len(t.split()) > 3 and re.match(r"(why|how|who|what|when|where|can|could|do|does|did|tell|is there|are there|should)\b", t):
            return None                 # a real question. The game waits
        self.game_at = self.clock()
        reply, over = self.game.hear(t, said)
        if over:
            self.game = None
        return reply

    # --- fun ---
    def _fun(self, t, said):
        if re.fullmatch(r"(tell me )?(another( one)?|one more|again another)|next( one)?", t) and self.last_fun:
            t = self.last_fun
        if reply := self._funny(t):
            self.last_fun = t
            return reply

    def _funny(self, t):
        if re.fullmatch(r"(tell me |do you know |say )?(a|another|one more|some)? ?(joke|jokes|something funny)|make me laugh", t):
            setup, end = self._one(knowledge.rows(knowledge.JOKES))
            return [Reply(setup, "mischievous", 0.5, pause=0.7), Reply(end, "laughing", 0.6, after="rimshot")]
        if re.fullmatch(r"(tell me |give me |do you know )?(a|an|another|some)? ?((fun|random|interesting|cool) )?facts?|tell me something( (interesting|cool|new))?", t):
            return Reply(self._one(knowledge.rows(knowledge.FACTS))[0], "starstruck", 0.5)
        if re.fullmatch(r"(tell me |say |give me )?(a|another)? ?tongue twisters?", t):
            return Reply(self._one(knowledge.rows(knowledge.TWISTERS))[0], "dizzy", 0.5)
        if re.fullmatch(r"(let's play |play |ask me )?(a )?would you rather( question)?", t):
            return Reply(self._one(knowledge.rows(knowledge.RATHER))[0], "curious", 0.6)
        if re.fullmatch(r"(say something nice|cheer me up|compliment me|give me a compliment|encourage me|motivate me)", t):
            return Reply(self._one(knowledge.rows(knowledge.NICE))[0], "love", 0.6)
        if re.fullmatch(r"(tell|read) (me )?(a|another) ((short|bedtime|good night|little) )*story|(bedtime )?story( time)?", t):
            story = [([p.strip() for p in line.split("|")] + ["", ""])[:3] for line in self._one(knowledge.STORIES).splitlines()]
            return [Reply(words, feeling or "neutral", 0.4, sound=sound, pause=0.5) for words, sound, feeling in story]
        if re.fullmatch(r"(start )?(danc(e|ing))( for me| with me| time)?|(let's|lets) dance|show me your moves", t):
            return Reply("", "excited", 0.6, screen=("music", {}), sound="dance")
        if re.fullmatch(r"(help me |let's )?(breathe|calm down|relax)( with me| together)?|(a |start a )?breathing exercise", t):
            steps = [Reply("Let's breathe together. Get comfortable.", "relieved", 0.3, pause=1.5)]
            for _ in range(4):
                steps += [Reply("Breathe in.", "sleepy", 0.2, pause=4), Reply("Hold.", "sleepy", 0.2, pause=3), Reply("And slowly out.", "relieved", 0.2, pause=6)]
            return [*steps, Reply("Well done. You can carry on by yourself, or rest.", "happy", 0.3)]
        for phrase, (words, feeling, sound) in knowledge.SECRETS.items():
            if re.fullmatch(phrase, t):
                return Reply(words, feeling, 0.6, sound=sound)

    # --- looking things up in its own head ---
    def _facts(self, t, said):
        r = self._raw(said)
        ask = re.sub(r"^(what's|what is|whats|how much is|calculate|work out|what does|tell me)( the answer to)? ", "", r)
        ask = re.sub(r" (equal|equals|make)$", "", ask)
        try:
            if tip := re.fullmatch(r"(?:an? )?(\d+)(?: ?%| percent) tip (?:on|for) \$?(\d+(?:\.\d+)?)(?: dollars)?", understand.digits(ask)):
                extra = float(tip[2]) * float(tip[1]) / 100
                return Reply(f"The tip is {_money(extra)}, so {_money(float(tip[2]) + extra)} in total.", "neutral", 0.4)
            total = understand.maths(ask)
            if total is not None:
                about = "about " if abs(total * 100 - round(total * 100)) > 1e-6 else ""
                return Reply(f"That's {about}{say(total)}.", "proud", 0.4)
        except ZeroDivisionError:
            return Reply("Nobody can divide by zero. Not even me.", "dizzy", 0.6)
        except OverflowError:
            return Reply("That number is too big for me.", "mind_blown", 0.6)
        if made := understand.convert(r):
            x, a, y, b = made
            if b in ("foot", "feet", "ft") and 3 <= y < 9 and understand.UNITS[a][2] not in ("feet", "inches"):       # someone's height
                inches = round(y * 12)
                return Reply(f"About {inches // 12} feet {_count(inches % 12, 'inch', 'inches')}.".replace(" 0 inches", ""), "neutral", 0.4)
            named = lambda n, u: {"f": "degrees Fahrenheit", "c": "degrees Celsius", "k": "kelvin"}.get(understand.HEAT.get(u)) or _plural(understand.UNITS[u][2] if len(u) < 4 or "_" in u else u, n)
            return Reply(f"{say(x)} {named(x, a)} is {'' if abs(y * 100 - round(y * 100)) < 0.02 else 'about '}{say(y)} {named(y, b)}.", "neutral", 0.4)
        if place := re.fullmatch(r"(?:what's|what is|do you know|tell me) the capital(?: city)? of (?:the )?(.+)", r):
            city = knowledge.CAPITALS.get(place[1])
            return Reply(f"It's {city.rstrip('.')}.", "proud", 0.4) if city else None
        if place := re.fullmatch(r"(?:what's the time|what time is it|what is the time|time)(?: right now| now)? in (.+)", r):
            zone = _zone(place[1])
            if zone:
                there = self.wall().astimezone(ZoneInfo(zone))
                gap = (there.date() - self.wall().date()).days
                return Reply(f"It's {clock_name(there)} in {place[1].title()}{' tomorrow' if gap > 0 else ' yesterday' if gap < 0 else ''}.", "neutral", 0.4)
            return None
        if word := re.fullmatch(r"(?:how do you |how to |how do i )?spell (?:the word )?([a-z']{2,20})", r):
            return Reply(f"{word[1].capitalize()}: {', '.join(word[1].replace(chr(39), '').upper())}.", "proud", 0.4)
        if count := re.fullmatch(r"count (down )?(?:from |to )?(\d+)", understand.digits(r)):
            n = int(count[2])
            if not 1 <= n <= 30:
                return Reply("I can count up to thirty.", "embarrassed", 0.4)
            return [Reply(f"{i}.", "excited", 0.3, pause=0.25) for i in (range(n, 0, -1) if count[1] else range(1, n + 1))] + ([Reply("Blast off!", "excited", 0.7, sound="rocket")] if count[1] else [])
        if echo := re.fullmatch(r"(?:repeat after me|copy me|say)[,:]? (.+)", r):
            if not re.match(r"(that|it|again|something|anything|a|an|the) ?\b|.* in [a-z]+$", echo[1]):
                words = _cased(echo[1], said)
                return Reply(words[0].upper() + words[1:200], "cheeky", 0.4)
        if later := re.fullmatch(r"what time (?:will it be|is it) in (.+)", r):
            if seconds := length(later[1]):
                return Reply(f"{clock_name(self.wall() + timedelta(seconds=seconds))}.", "neutral", 0.4)
        if re.fullmatch(r"(what's|what is|how's) the moon( like)?( tonight| today| phase)?|what phase is the moon( in)?|(what's the )?moon phase", r):
            return Reply(f"Tonight it's {understand.moon(self._today())}.", "daydreaming", 0.5)

    def _choose(self, t, said):
        r = self._raw(said)
        found = re.fullmatch(r"(?:pick|choose|decide|you pick|you choose|help me (?:pick|choose|decide))(?: one)?(?: for me)?(?: between| from)?[:,]? (.+)|(?:should i|should we) (?:have|eat|watch|play|wear) (.+ or .+)", r)
        if found:
            options = [o.strip() for o in re.split(r",\s*(?:or|and)\s+|,|\s+or\s+" + (r"|\s+and\s+" if " or " not in r else ""), found[1] or found[2]) if o.strip()]
            if len(options) > 1 and not re.match(r"(a |any )?(random )?(number|card)", options[0]):
                return Reply(f"{self.rng.choice(options).capitalize()}!", "excited", 0.6, sound="drumroll")
        if re.fullmatch(r"(pick|draw|choose) (a|me a) (random )?card", t):
            return Reply(f"The {self.rng.choice(['ace', *map(str, range(2, 11)), 'jack', 'queen', 'king'])} of {self.rng.choice(['hearts', 'spades', 'clubs', 'diamonds'])}.", "mischievous", 0.5, sound="card_flip")

    # --- dates ---
    def _dates(self, t, said):
        r, m, today = self._raw(said), self.memory, self._today()
        if keep := re.fullmatch(r"(?:remember (?:that )?)?(my|our|[a-z]+'s) (.{2,40}?) is (?:on )?(.+)", r):
            day = understand.the_date(keep[3], today)
            if day and not re.fullmatch("|".join(["today", "tomorrow", "tonight"]), keep[3]):
                name = f"{keep[1]} {keep[2]}"
                every = "birthday" in name or "anniversary" in name
                m["dates"] = {**m["dates"], name: [day.month, day.day] if every else [day.month, day.day, day.year]}
                return Reply(f"Got it, {_yours(name)} is {day_name(day, today)}.", "happy", 0.5)
        if born := re.fullmatch(r"i was born (?:on )?(.+)", r):
            day = understand.day_and_year(born[1], today)
            if day and day < today:
                m["dates"] = {**m["dates"], "my birthday": [day.month, day.day]}
                m["born"] = day.year
                return Reply(f"Got it, {day:%B} {day.day}, {day.year}. You're {_age(m, today)}.", "happy", 0.5)
        if re.fullmatch(r"how old am i|what's my age", r):
            if m["born"] and "my birthday" in m["dates"]:
                return PRIVATE if m["guest"] else Reply(f"You're {_age(m, today)}.", "proud", 0.5)
            return Reply("Say, I was born on, and then the date with the year.", "curious", 0.4)
        if re.fullmatch(r"is (it|this|this year) a leap year( this year)?", r):
            leap = today.year % 4 == 0 and (today.year % 100 != 0 or today.year % 400 == 0)
            return Reply(f"{'Yes' if leap else 'No'}, {today.year} {'is' if leap else 'is not'} a leap year.", "neutral", 0.4)
        found = re.fullmatch(r"(?:how (?:long|many days|many sleeps|many weeks)(?: is it| are there| left)?(?: until| till| to| before)|when(?:'s| is)|countdown to) (?:the )?(.+)", r)
        if found:
            name = re.sub(r"\bnext ", "", found[1])
            if name in m["dates"] and m["guest"]:
                return PRIVATE
            saved = m["dates"].get(name)
            day = (understand._next(today, lambda y: date(y, *saved)) if len(saved) == 2 else date(saved[2], saved[0], saved[1])) if saved else understand.the_date(name, today)
            if day:
                away = (day - today).days
                length = "It's today!" if away == 0 else "It's tomorrow!" if away == 1 else f"It was {-away} day{'s' * (away != -1)} ago." if away < 0 else f"{away} days. It's on {day:%A}, {day:%B} {day.day}."
                return Reply(length, "excited" if 0 <= away < 8 else "neutral", 0.6)
            if re.match(r"(my|our) ", name):
                return Reply(f"You haven't told me. Say, {name} is on, and then the date.", "curious", 0.4)
        if found := re.fullmatch(r"what day (?:of the week )?(?:is|was|will) (?:it (?:on )?)?(.+?)(?: be| on)?", r):
            day = understand.the_date(found[1], today)
            if day:
                return Reply(f"{day:%A}{'' if day.year == today.year else f', in {day.year}'}.", "neutral", 0.4)

    # --- lists, notes and where things are ---
    def _keep(self, t, said):
        r, m = self._raw(said), self.memory
        if found := re.fullmatch(r"(?:take a note|make a note|note this|note to self|note(?: that)?|write (?:this )?down)[:,]?(?: that)? (.+)", r):
            if len(m["notes"]) >= 200:
                return Reply("My notebook is full. Say, clear my notes.", "worried", 0.4)
            note = _cased(found[1], said)
            m["notes"] = [*m["notes"], [f"{self.wall():%Y-%m-%d %H:%M}", note[:300]]]
            return Reply("Noted.", "happy", 0.4, sound="pencil")
        if re.fullmatch(r"(read|what are|show me|tell me)( me)? my (last )?notes?", t):
            if m["guest"]:
                return PRIVATE
            some = m["notes"][-1:] if "last" in t or t.endswith("note") else m["notes"][-5:]
            return Reply(" ".join(_first(w.rstrip(".")) + "." for _, w in some) if some else "You have no notes.", "neutral", 0.4)
        if re.fullmatch(r"(delete|remove|forget|scratch) (my |the |that )?last note", t):
            if not m["notes"]:
                return Reply("You have no notes.", "neutral", 0.3)
            m["notes"] = m["notes"][:-1]
            return Reply("Deleted.", "neutral", 0.3)
        if re.fullmatch(r"(clear|delete|forget) (all )?(of )?my notes", t):
            self.unsure = lambda: (m.__setitem__("notes", []), Reply("Your notes are gone.", "neutral", 0.4))[1]
            return Reply(f"Delete all {len(m['notes'])} notes? Say yes or no.", "worried", 0.4)
        # where things are
        found = re.fullmatch(r"(?:i(?:'ve)? (?:put|stored|hid)|remember i (?:put|left)) (?:my|the) (.{2,40}?) ((?:in|on|under|behind|inside|at|next to|by|near|with|above|below) .{2,60})", r) or \
            re.fullmatch(rf"(?:i(?:'ve)? (?:left|keep) )?(?:my|the) ((?:[a-z]+ )?(?:{'|'.join(THINGS)}))(?: is| are)? ((?:in|on|under|behind|inside|next to|by|near|above|below) .{{2,60}})", r)
        if found:
            m["places"] = {**m["places"], found[1]: found[2]}
            return Reply(f"Okay. Your {found[1]}, {_yours(found[2])}. I'll remember.", "happy", 0.4)
        if found := re.fullmatch(r"where(?:'s| is| are| did i (?:put|leave)| have i (?:put|left)) (?:my|the) (.+)", r):
            name = get_close_matches(found[1], m["places"], 1, 0.75)
            if name:
                return PRIVATE if m["guest"] else Reply(f"You said {_yours(m['places'][name[0]])}.", "proud", 0.5)
            if "did i" in r or "have i" in r or found[1].split()[-1] in THINGS:
                return Reply(f"You haven't told me where your {found[1]} went.", "sad", 0.4)
            return None
        # to-dos and other lists
        if found := re.fullmatch(r"(?:did i (?:add|put)|is there|do i have|have i got|is|are) (.+?) (?:to|on|in) (?:my |the |our )(.*?) ?list", r):
            if m["guest"]:
                return PRIVATE
            name = found[2] if re.sub(r"[ -]", "", found[2]) not in ("todo", "") else "to-do"
            items = [x["text"] for x in self.lists.todos if not x["done"]] if name == "to-do" and self.lists else m["lists"].get(name, [])
            there = any(words(found[1]) <= words(i) for i in items)
            return Reply(f"Yes, it's on your {name} list." if there else f"No, it isn't on your {name} list.", "happy" if there else "neutral", 0.4)
        if found := re.fullmatch(r"(?:add|put) (.+?) (?:to|on|onto|in) (?:my |the |our )?(.*?) ?list", r):
            name = re.sub(r"[ -]", "", found[2])
            items = [i.strip() for i in re.split(r",\s*(?:and\s+)?" + (r"|\s+and\s+" if name not in ("todo", "") else ""), found[1]) if i.strip()]
            items = [_cased(i, said) for i in items]
            if name in ("todo", "") and self.lists:
                for item in items:
                    try:
                        self.lists.add(item)
                    except ValueError as e:
                        return Reply(f"Sorry, {e}.", "worried", 0.4)
            else:
                key = "to-do" if name in ("todo", "") else found[2]
                m["lists"] = {**m["lists"], key: [*m["lists"].get(key, []), *items][-100:]}
            return Reply(f"Added {listed(items)}.", "happy", 0.4, sound="todo_done")
        if found := re.fullmatch(r"(?:what's|what is|read|show me|tell me)(?: me)?(?: on)? (?:my |the |our )(.*?) ?list|what (?:do i have|have i got) to do(?: today)?|what are my to-?dos", r):
            if m["guest"]:
                return PRIVATE
            name = found[1] if re.sub(r"[ -]", "", found[1] or "") not in ("todo", "") else "to-do"
            if name == "to-do" and self.lists:
                items = [x["text"] for x in self.lists.todos if not x["done"]]
                card = ("todo", dict(items=[(x, False) for x in items[:3]])) if items else ()
            else:
                items, card = m["lists"].get(name, []), ()
            if not items:
                return Reply(f"Your {name} list is empty.", "relieved", 0.4)
            more = f", and {len(items) - 8} more" if len(items) > 8 else ""
            return Reply(f"{_first(listed(items[:8]))}{more}.", "neutral", 0.4, screen=card)
        if found := re.fullmatch(r"(?:clear|empty|delete) (?:my |the |our )(.*?) ?list", r):
            name = found[1] or "to-do"
            if name in m["lists"]:
                m["lists"] = {k: v for k, v in m["lists"].items() if k != name}
                return Reply(f"Your {name} list is clear.", "relieved", 0.4)
        if found := re.fullmatch(r"(?:take|remove|cross|tick|check|mark) (?:off )?(.+?)(?: (?:off|from|on|as) .*)?", r):
            for name, items in m["lists"].items():
                if hit := get_close_matches(found[1], items, 1, 0.75):
                    m["lists"] = {**m["lists"], name: [i for i in items if i != hit[0]]}
                    return Reply(f"{hit[0].capitalize()} is off your {name} list.", "happy", 0.4, sound="todo_done")
    # --- reminders, habits and gentle nudges ---
    def _remind(self, t, said):
        r, m = self._raw(said), self.memory
        if days := re.search(rf"\b(?:every|on|each) ((?:(?:week ?day|week ?end|{'|'.join(understand.DAYS)})s?(?:,? and |, )?)+)( morning| afternoon| evening| night)?s?\b", r):
            plural = re.match(r"(every|each)\b", days[0]) or days[1].endswith("s")
            if r.startswith("remind me") and plural:
                return self._weekly(r[9:days.start()] + " " + r[days.end():], days[1], (days[2] or "").strip(), said)
        daily = re.fullmatch(r"remind me (?:to (.+?) )?(?:every ?(?:single )?(day|morning|afternoon|evening|night)|(daily))(?: at (.+?))?(?: to (.+))?", r)
        if daily and (daily[1] or daily[5]):
            text, part = daily[1] or daily[5], daily[2] or "day"
            at = understand.the_time(f"{daily[4]} in the {part}" if daily[4] and part in ("morning", "afternoon", "evening") else daily[4] or
                                     {"afternoon": "2 pm", "evening": "7 pm", "night": "9 pm"}.get(part, "9 am")) or understand.the_time(daily[4] or "")
            if at:
                hour = at[0] + 12 * (not at[2] and at[0] < (12 if part == "night" else 7))
                m["nudges"] = [n for n in m["nudges"] if n[0] != text][-9:] + [[text, f"{hour:02}:{at[1]:02}"]]
                self.nudged.pop(text, None)
                return Reply(f"Okay, every day at {clock_name(datetime(2000, 1, 1, hour, at[1]))}, to {_yours(text)}.", "happy", 0.4)
        if re.match(r"remind me .*\bevery (week|month|year)", r):
            return Reply("I can only repeat things every few minutes or hours, or on days of the week.", "embarrassed", 0.4)
        every = re.fullmatch(r"remind me (?:to (.+?) )?every (.+?)(?: to (.+))?", r)
        if every and (every[1] or every[3]):
            text, gap = every[1] or every[3], length(every[2] if re.search(r"\d|\ban?\b|half", every[2]) or every[2].split()[0] in SMALL_WORDS else "1 " + every[2])
            if gap:
                if gap < 300:
                    return Reply("That's a lot of reminding. Five minutes is my shortest.", "exhausted", 0.4)
                m["nudges"] = [n for n in m["nudges"] if n[0] != text][-9:] + [[text, gap]]
                self.nudged[text] = self.clock()
                return Reply(f"Okay, every {_each(gap)}, to {_yours(text)}. I'll skip it in quiet time.", "happy", 0.4)
        if stop := re.fullmatch(r"stop reminding me(?: to| about)?(?: (.+))?", r):
            hit = get_close_matches(stop[1], [n[0] for n in m["nudges"]], 1, 0.6) if stop[1] else [n[0] for n in m["nudges"]]
            if hit:
                m["nudges"] = [n for n in m["nudges"] if n[0] not in hit]
                return Reply("Okay, I'll stop.", "relieved", 0.4)
            return Reply("I'm not nudging you about that.", "confused", 0.4)
        if found := re.match(r"(?!remind me (?:what|how|who|why|where|when|if|of)\b)(?:set a reminder|remind me|make a reminder)(?: to| that| about| for)? ?(.*)", r):
            if not self.lists:
                return None
            now = self.wall()
            moment, text = understand.when(found[1], now)
            text = _cased(re.sub(r"^(to|that|about) |^(on|at|for)$", "", text).strip(" ,"), said)
            if not text:
                return Reply("Remind you of what? Say, remind me to call Sam at four.", "curious", 0.4)
            if not moment:
                return Reply(f"When? Say, remind me to {_yours(text)} at four, or in ten minutes.", "curious", 0.4)
            try:
                self.lists.remind(text, moment)
            except ValueError:
                return Reply("That time has already passed.", "confused", 0.4)
            soon = (moment - now).total_seconds()
            at = f"in {spoken(soon)}" if soon < 3600 else f"{day_name(moment.date(), now.date())} at {clock_name(moment)}"
            return Reply(f"Okay, I'll remind you {at}: {_yours(text)}.", "happy", 0.4, sound="reminder")
        if self.lists and re.fullmatch(r"(what are|read|tell me|show me|do i have any|list) ?(my )?reminders", t):
            if m["guest"]:
                return PRIVATE
            some = self.lists.reminders[:5]
            nudges = [f"Every {_each(gap)}, {_yours(text)}" for text, gap in m["nudges"]]
            return Reply(". ".join([f"{day_name(x['when'].date(), self._today()).capitalize()} at {clock_name(x['when'])}, {_yours(x['text'])}" for x in some] + nudges) + "." if some or nudges else "You have no reminders.", "neutral", 0.4)
        if self.lists and (found := re.fullmatch(r"(?:cancel|delete|remove|forget|clear) (?:(all )?(?:of )?my reminders?|(?:the |my )?reminder (?:to|about|for) (.+))", r)):
            with self.lists.lock:
                old = self.lists.reminders
                hit = get_close_matches(found[2], [x["text"].lower() for x in old], 1, 0.5) if found[2] else [x["text"].lower() for x in old] if found[1] or r.endswith("s") or len(old) == 1 else []
                if found[2] and (nudge := get_close_matches(found[2], [n[0] for n in m["nudges"]], 1, 0.5)):
                    m["nudges"] = [n for n in m["nudges"] if n[0] != nudge[0]]
                    if not hit:
                        return Reply("Cancelled.", "relieved", 0.4)
                if found[1]:
                    m["nudges"] = []
                if not hit and not found[1]:
                    return Reply("Which one? Say, cancel the reminder to, and what it was." if old else "You have no reminders.", "curious", 0.4)
                self.lists.reminders = [x for x in old if x["text"].lower() not in hit]
                self.lists._save()
            return Reply("Cancelled.", "relieved", 0.4)
        # habits
        if found := re.fullmatch(r"(?:start |begin )?(?:track(?:ing)?|new habit|add (?:a )?habit)(?: a habit)?(?: called| of)?[:,]? (.{2,40})", r):
            m["habits"] = {**m["habits"], found[1]: m["habits"].get(found[1], [])}
            return Reply(f"I'll track {_yours(found[1])}. Say, I did {_yours(found[1])}, each day.", "determined", 0.5)
        if m["habits"]:
            if found := re.fullmatch(r"(?:i did|i've done|i just did|done with|i finished|log|check off) (?:my )?(.+?)(?: today)?", r):
                if name := next(iter(get_close_matches(found[1], m["habits"], 1, 0.6)), None):
                    days = sorted({*m["habits"][name], self._today().isoformat()})[-400:]
                    m["habits"] = {**m["habits"], name: days}
                    n = _streak(days, self._today())
                    return Reply(f"{'Day one of ' + name + '. Every streak starts here.' if n == 1 else f'{n} days in a row for {name}!'}", "proud", 0.6, sound="level_up" if n in (3, 7, 14, 30, 50, 100, 365) else "correct")
            if re.fullmatch(r"(how are|what are|show me|read) my (habits|streaks)|how am i doing with my habits", t):
                return Reply(". ".join(f"{name.capitalize()}, {_streak(days, self._today())} day{'s' * (_streak(days, self._today()) != 1)}" for name, days in m["habits"].items()) + ".", "proud", 0.5)
            if found := re.fullmatch(r"(?:stop tracking|forget the habit|delete the habit|remove the habit)(?: of)? (.+)", r):
                if name := next(iter(get_close_matches(found[1], m["habits"], 1, 0.6)), None):
                    m["habits"] = {k: v for k, v in m["habits"].items() if k != name}
                    return Reply(f"Okay, I stopped tracking {name}.", "relieved", 0.4)
        if self.lists and (found := re.fullmatch(r"(?:mark|tick off|check off|cross off|i finished|i've finished|i did|i've done|finish) (.+?)(?: (?:as )?(?:done|finished|off|complete))?", r)):
            wanted = words(found[1])
            match = next((x["text"] for x in self.lists.todos if not x["done"] and wanted and wanted <= words(x["text"])), "")
            if done := match and self.lists.finish(match):
                return Reply(f"Nice work. {_first(done)} is done.", "proud", 0.6, sound="todo_done")

    def _weekly(self, rest, days, part, said):
        found = re.search(r"\bat (.+?)(?= to |$)", rest)
        at = found and (understand.the_time(f"{found[1]} in the {part}" if part in ("morning", "afternoon", "evening") else found[1]) or understand.the_time(found[1]))
        text = _cased(re.sub(r"^\s*(to|about) |\s+$", "", re.sub(r"\s+", " ", rest[:found.start()] + rest[found.end():] if found else rest).strip()), said)
        if not text or (found and not at):
            return Reply("Say it like, remind me every Monday at six to take out the trash.", "curious", 0.4)
        hour, minute, sure = at or ({"afternoon": 14, "evening": 19, "night": 21}.get(part, 9), 0, True)
        hour += 12 * (not sure and hour < 7)
        on = sorted({i for i, d in enumerate(understand.DAYS) if d in days} | ({0, 1, 2, 3, 4} if re.search("week ?day", days) else set()) | ({5, 6} if re.search("week ?end", days) else set()))
        gap = f"{hour:02}:{minute:02} {''.join(map(str, on))}"
        self.memory["nudges"] = [n for n in self.memory["nudges"] if n[0] != text][-9:] + [[text, gap]]
        self.nudged.pop(text, None)
        return Reply(f"Okay, every {_each(gap)}, to {_yours(text)}.", "happy", 0.4)

    def nudges_due(self, good_moment=True):
        """Regular ones. "Every hour" is skipped at a bad moment, "every day at nine" waits for a good one."""
        now, wall, out = self.clock(), self.wall(), []
        for text, gap in self.memory["nudges"]:
            if isinstance(gap, str):
                day, ready = f"{wall:%Y-%m-%d}", f"{wall:%H:%M}" >= gap[:5] and str(wall.weekday()) in (gap[6:] or "0123456")
                if self.nudged.setdefault(text, day if ready else "") == day or not ready or not good_moment:
                    continue
                self.nudged[text] = day
            elif now - self.nudged.setdefault(text, now) >= gap:
                self.nudged[text] = now
                if not good_moment:
                    continue
            else:
                continue
            out.append(Reply(f"Time to {_yours(text)}.", "happy", 0.4, sound="reminder"))
        return out

    def reminders_due(self):
        return [Reply(f"Reminder: {_yours(r['text'])}.", "excited", 0.5, sound="reminder") for r in self.lists.due()] if self.tells and self.lists else []

    # --- focus and stopwatch ---
    def _work(self, t, said):
        if found := re.fullmatch(r"(?:start (?:a )?|let's |lets |begin (?:a )?|i (?:need|want) to |help me )?(?:focus|pomodoro|study|work|deep work)(?: (?:session|time|mode|timer|with me))*(?: for (.+))?", t):
            if found[1] and not length(found[1]):
                return None
            work = length(found[1] or "") or 1500
            self.focus = dict(work=work, rest=300 if work >= 900 else 60, until=self.clock() + work, resting=False, rounds=0)
            return Reply(f"Okay, {spoken(work)} of focus. I'll be right here, being quiet.", "determined", 0.5, sound="focus_start",
                         screen=("focus", dict(label="FOCUS", seconds=work, total=work)))
        if pause := re.fullmatch(r"(?:i'm |i am |let's |i want to |i need to |time to )?(?:going to )?(?:take|taking|have|having|need) a (?:short |quick |little )?break(?: for (.+))?|break time", t):
            seconds = length(pause[1] or "") or 300
            if self.focus:
                self.focus.update(resting=True, rounds=self.focus["rounds"] + 1, until=self.clock() + seconds)
            else:
                self.timers.append([self.clock() + seconds, "break", seconds])
            return Reply(f"Good idea. {spoken(seconds).capitalize()}. I'll tell you when it's over.", "happy", 0.5, sound="break_time", screen=("break_time", dict(message="Stretch!")))
        if not self.focus:
            return None
        if re.fullmatch(r"(stop|end|cancel|quit|finish)( the| my)? ?(focus(ing)?|pomodoro|study(ing)?|work(ing)?|session|deep work)( session| time| mode)?|i'm done (working|studying|focusing)", t):
            rounds, self.focus = self.focus["rounds"], None
            return Reply(f"Good work. You finished {rounds} round{'s' * (rounds != 1)}." if rounds else "Okay, no more focus time.", "proud" if rounds else "neutral", 0.5)
        if re.fullmatch(r"(how (long|much time)( is)? left|how much longer|time left)( in the session| of focus| to focus)?", t) and not self.timers:
            left = self.focus["until"] - self.clock()
            return Reply(f"{spoken(left).capitalize()} until {'work' if self.focus['resting'] else 'your break'}.", "neutral", 0.4)

    def focus_due(self):
        f = self.focus
        if not f or self.clock() < f["until"]:
            return []
        f["resting"] = not f["resting"]
        if f["resting"]:
            f["rounds"] += 1
            rest = f["rest"] * (3 if f["rounds"] % 4 == 0 else 1)
            f["until"] = self.clock() + rest
            return [Reply(f"Time for a break. {spoken(rest).capitalize()}. Stand up and stretch.", "happy", 0.5, sound="break_time", screen=("break_time", dict(message="Stretch!")))]
        f["until"] = self.clock() + f["work"]
        return [Reply("Break's over. Back to it, or say, stop focusing.", "determined", 0.5, sound="focus_start", screen=("focus", dict(label="FOCUS", seconds=f["work"], total=f["work"])))]

    def _stopwatch(self, t, said):
        if re.fullmatch(r"((start|begin|reset|restart) (a |the |my )?)?stop ?watch", t):
            self.watch = [self.clock(), 0]
            return Reply("Go!", "excited", 0.5, sound="countdown_go")
        if self.watch:
            passed = self.clock() - self.watch[0]
            if re.fullmatch(r"lap( time)?", t):
                lap, self.watch[1] = passed - self.watch[1], passed
                return Reply(f"Lap: {spoken(lap)}.", "excited", 0.4, sound="point")
            if re.fullmatch(r"(stop|end)( the| my)? stop ?watch|(stop|time)", t):
                self.watch = None
                return Reply(f"Stopped. {spoken(passed).capitalize()}.", "proud", 0.5)
            if re.fullmatch(r"(how long( has it been)?|(check|what's on) the stop ?watch|how much time( has passed)?)", t):
                return Reply(f"{spoken(passed).capitalize()} so far.", "neutral", 0.4)

    # --- its own settings ---
    def _alarm(self, t, said):
        r = self._raw(said)
        found = re.fullmatch(r"(?:set |make |change |move )?(?:an? |the |my )?alarm (?:for |to |at )?(.+)|wake me(?: up)?(?: at| for)? (.+)", r)
        time = found and understand.the_time(re.sub(r"^at |( tomorrow(?= morning)| tomorrow| every ?day| daily| each day| every morning)+$", "", found[1] or found[2]), morning=True)
        if found and not time and (seconds := length(found[1] or found[2])):
            return self._timer(f"set a wake up timer for {spoken(seconds)}", said)
        if found and not time:              # "seven thirty tomorrow morning"
            time = understand.the_time(re.sub(r"(?: tomorrow)?(?: in the)? (morning|afternoon|evening)$", r" in the \1", found[1] or found[2]))
        about = time or re.fullmatch(r"(cancel|delete|turn off|remove|stop)( the| my| all)? alarms?|(when|what time)('s| is) (my|the) alarm( set)?( for)?|what's my alarm|do i have an alarm( set)?|snooze( (it|the alarm))?", t)
        if not about:
            return None
        if not self.body:
            return Reply("My alarm clock only works when all of me is running.", "embarrassed", 0.4)
        if time:
            at = f"{time[0]:02}:{time[1]:02}"
            self.body(lambda face: (face.settings.change(alarm=at), face.settings.save()))
            return Reply(f"Your alarm is set for {clock_name(datetime(2000, 1, 1, *time[:2]))}, every day.", "happy", 0.5, sound="saved")
        alarm = self.body(lambda face: face.settings.alarm)
        if t.startswith("snooze"):
            if self.body(lambda face: face.ringing and (face.snooze() or True)):
                return Reply("Nine more minutes.", "sleepy", 0.5)
            return Reply("I'm not ringing.", "confused", 0.4)
        if re.match(r"(cancel|delete|turn off|remove|stop)", t):
            self.body(lambda face: (face.settings.change(alarm=""), face.settings.save()))
            return Reply("Your alarm is off." if alarm else "You have no alarm set.", "relieved", 0.4)
        return Reply(f"It's set for {_at(alarm)}." if alarm else "You have no alarm set.", "neutral", 0.4)

    def _screen(self, t, said):
        if not self.body:
            return None
        r, change = self._raw(said), None
        light = self.body(lambda face: face.settings.brightness)
        if found := re.fullmatch(r"(?:set |turn |change )?(?:the |your )?(?:screen )?brightness (?:to |at )?(\d+)(?: ?%| percent)?", understand.digits(r)):
            change = dict(brightness=min(100, max(5, int(found[1]))) / 100)
        elif re.fullmatch(r"(dim|turn down) (the |your )?(screen|lights?|face|brightness)|(be |get )?(dimmer|less bright)|(the |your )?(screen|brightness) down", t):
            change = dict(brightness=max(0.05, round(light - 0.25, 2)))
        elif re.fullmatch(r"(brighten|turn up) (the |your )?(screen|face|brightness)|(be |get )?brighter|(the |your )?(screen|brightness) up", t):
            change = dict(brightness=min(1, round(light + 0.25, 2)))
        elif found := re.fullmatch(r"(?:show|be|turn into)(?: me)? (?:an?|the|your) ?(big |full |full screen |small |little )?(alarm )?clock", t):
            change = dict(mode="alarm_clock" if found[2] else "full_clock" if (found[1] or "").startswith(("big", "full")) else "clock")
        elif re.fullmatch(r"(show|go back to) (me )?(just )?your (face|eyes)|(hide|turn off) the clock|just your (face|eyes)", t):
            change = dict(mode="face")
        elif found := re.fullmatch(r"(?:sleep|your bedtime is|dim yourself|go to bed)(?: every (?:day|night))? from (.+?) (?:to|until|till) (.+)", r):
            a, b = understand.the_time(found[1]), understand.the_time(found[2], morning=True)
            if a and b:
                start = a[0] % 12 + 12 if not a[2] and 5 <= a[0] < 12 else 0 if not a[2] and a[0] == 12 else a[0]
                change = dict(sleep_from=f"{start:02}:{a[1]:02}", sleep_to=f"{b[0]:02}:{b[1]:02}")
        elif re.fullmatch(r"(turn |switch )?(the |your )?screen off|(turn|switch) off (the |your )?(screen|display)", t):
            self.memory["light"] = light or 1.0
            change = dict(brightness=0)
        elif re.fullmatch(r"(turn |switch )?(the |your )?screen (back )?on|(turn|switch) on (the |your )?(screen|display)", t):
            change = dict(brightness=self.memory["light"])
        elif re.fullmatch(r"(no|cancel your|turn off your|forget your) bedtime", t):
            change = dict(sleep_from="", sleep_to="")
        if change:
            self.body(lambda face: (face.settings.change(**change), face.settings.save()))
            if change.get("sleep_from"):
                return Reply(f"Okay, I'll sleep from {_at(change['sleep_from'])} to {_at(change['sleep_to'])} every night.", "sleepy", 0.4)
            return Reply("How's that?" if "brightness" in change else "Okay.", "happy", 0.4)

    def _manner(self, t, said):
        """How it talks."""
        m = self.memory
        if re.fullmatch(r"(say|repeat) (that|it)( again)?|what( did you say)?|huh|come again|pardon( me)?|one more time|(say (that |it )?)?again|i didn't (hear|catch) (that|you)", t):
            return Reply("", do="repeat")
        if re.fullmatch(r"(say|repeat) (that|it) (again )?(slower|more slowly|slowly)|(say (that|it) )?slower", t):
            return Reply("", do="slower")
        for words, setting, value, answer in (
                (r"(talk|speak) (a (bit|little) )?(slower|more slowly)", "pace", min(1.6, round(m["pace"] + 0.15, 2)), "Okay, like this?"),
                (r"(talk|speak) (a (bit|little) )?(faster|more quickly|quicker)", "pace", max(0.8, round(m["pace"] - 0.15, 2)), "Okay, like this?"),
                (r"(talk|speak|say) less|(be|keep (it|your answers)) (brief|short|shorter)|shorter answers", "talk", "short", "Okay. Short."),
                (r"(talk|speak|say) more|longer answers|give me more detail", "talk", "long", "Okay, I'll say a bit more from now on."),
                (r"(talk|speak) (a )?normal(ly)? (amount|length)|normal answers", "talk", "normal", "Okay, back to normal."),
                (r"whisper|(talk|speak) (quietly|softly)|use your inside voice", "whisper", True, "Okay. Whispering."),
                (r"stop whispering|(you can )?stop talking quietly|(use your )?normal volume", "whisper", False, "Okay, normal volume."),
                (r"(turn on |start )?(guest|company|visitor) mode( on)?|(we|i) have (guests|company)", "guest", True, "Hello, guests! I'm {name}. Private things stay private until you say, guest mode off."),
                (r"(turn off |stop |end )(guest|company|visitor) mode|(guest|company|visitor) mode off|(the |my )?guests (are gone|left)", "guest", False, "Okay, it's just us again.")):
            if re.fullmatch(words, t):
                m[setting] = value
                return Reply(answer.format(name=m["name"]), "happy", 0.4)
        if found := re.fullmatch(r"(?:talk|speak|act) like (an? [a-z ]{3,30})", t):
            if "robot" not in found[1]:
                m["style"] = found[1]
                return Reply(f"Okay, I'll talk like {found[1]} when I'm thinking with Claude. Say, talk like yourself, to stop.", "mischievous", 0.6)
        if re.fullmatch(r"(talk|speak|act) like (yourself|you|normal)|be yourself|stop (talking|acting) like .+", t) and m["style"]:
            m["style"] = ""
            return Reply("Okay, back to being me.", "relieved", 0.5)

    def _night(self, t, said):
        m = self.memory
        if found := re.fullmatch(r"(?:change |set |make )?(?:my |the )?good ?night sound (?:to |is )?(.+)|no (?:more )?good ?night sound", t):
            from . import sounds
            name = sounds.find(found[1] or "")
            if found[1] and (not name or sounds.SOUNDS[name][0] != "Background"):
                return Reply("I can play rain, ocean, fireplace, forest, night, cafe, brown noise or spaceship.", "curious", 0.4)
            m["night_sound"] = name
            return Reply("Okay, I'll remember that.", "happy", 0.4)
        if not re.fullmatch(r"good ?night( .{1,20})?|(it's )?bed ?time|i'm going to (bed|sleep)", t):
            return None
        parts, alarm = ["Good night."], self.body(lambda face: face.settings.alarm) if self.body else ""
        if alarm:
            parts.append(f"Your alarm is set for {_at(alarm)}.")
        if self.lists and not m["guest"]:
            tomorrow = [x for x in self.lists.reminders if x["when"].date() == self._today() + timedelta(self.wall().hour >= 5)]
            if tomorrow:
                parts.append(f"First reminder: {_yours(tomorrow[0]['text'])}, at {clock_name(tomorrow[0]['when'])}.")
        sound = m["night_sound"] if self.effects and self.effects.has(m["night_sound"]) else ""
        return Reply(" ".join(parts), "sleepy", 0.6, do="goodnight", sound=sound, seconds=1800)

    def _sky(self, t, said):
        if not self.weather or not re.fullmatch(r"(what's|what is|how's|how is|tell me)( the)? (weather|temperature|forecast)( like)?( (outside|today|tomorrow|right now|tonight))*|(will it|is it going to) (rain|snow)( today| tomorrow)?|is it (cold|hot|warm|raining|snowing|sunny|cloudy|windy)( outside| out)?( today)?|do i need (an umbrella|a coat|a jacket)( today| tomorrow)?|how (hot|cold|warm) is it( outside| today)*", t):
            return None
        from rocky_helpers.google import NotReady
        old = ""
        try:
            w = self.weather.now()
        except NotReady as problem:
            if not (last := self.weather.saved()):
                return Reply(str(problem), "worried", 0.4)
            made, w = last
            hours = (self.wall().timestamp() - made) / 3600
            if hours > 48:
                return Reply("I can't get the weather, and my last forecast is too old.", "worried", 0.4)
            old = f"I'm offline, but {spoken(round(hours) * 3600) if hours >= 1 else 'a little while'} ago this was the forecast. "
        name = f"{self._today() + timedelta('tomorrow' in t):%A}"
        day = next((d for d in w["days"] if d["day"] == name), None)
        if not day:
            return Reply("My last forecast doesn't reach that far.", "worried", 0.4)
        now = f"It's {w['now']} degrees and {w['sky'].lower()}. " if "tomorrow" not in t and not old else ""
        return Reply(f"{old}{now}{'Tomorrow' if 'tomorrow' in t else 'Today'}: {day['sky'].lower()}, high of {day['high']}, low of {day['low']}, {day['rain_chance']} percent chance of rain.", "neutral", 0.4,
                     screen=("weather", dict(temperature=f"{day['high'] if 'tomorrow' in t else w['now']}°", sky=day["sky"] if "tomorrow" in t else w["sky"])))

    # --- shortcuts ---
    def _shortcuts(self, t, said):
        m, r = self.memory, self._raw(said)
        if self.running:
            return None
        if t in m["shortcuts"]:
            return Reply("", "happy", 0.4, do="run", steps=tuple(m["shortcuts"][t]))
        if found := re.fullmatch(rf"when(?:ever)? i say (.+?),? (?:then |you should |i want you to )?((?:{COMMAND})\b.+)", r):
            name = re.sub(r"[^a-z0-9' ]", "", found[1]).strip()
            steps = [s.strip(" ,.") for s in re.split(rf",? (?:and then|then|and)(?= {COMMAND}\b)|,(?= {COMMAND}\b)", found[2]) if s.strip(" ,.")]
            if len(name) < 3 or self._power(name, name) or name in ("yes", "stop"):
                return Reply("I need that phrase for something else. Pick another one.", "worried", 0.4)
            m["shortcuts"] = {**m["shortcuts"], name: steps[:8]}
            return Reply(f"Okay. When you say {name}, I'll {listed(_yours(s) for s in steps[:8])}.", "proud", 0.5)
        if re.fullmatch(r"(what are|list|tell me|show me) (my|your|the) shortcuts|what shortcuts (do you have|do i have|are there)", t):
            return Reply(f"You have {listed(m['shortcuts'])}." if m["shortcuts"] else "None yet. Say, when I say movie time, dim the screen and play rain.", "neutral", 0.4)
        if found := re.fullmatch(r"(?:forget|delete|remove) (?:the |my )?shortcut (?:called |for )?(.+)", t):
            name = get_close_matches(found[1], m["shortcuts"], 1, 0.7)
            if name:
                m["shortcuts"] = {k: v for k, v in m["shortcuts"].items() if k != name[0]}
            return Reply("Okay, that shortcut is gone." if name else "I don't have that shortcut.", "neutral", 0.4)

    def _about(self, t, said):
        if self.briefing and re.fullmatch(r"(give me |read me |tell me )?(my |the )?(daily |morning )?(briefing|update)|(what's|what does) my day( look)? like|what's (on )?(for )?today", t):
            if self.memory["guest"]:
                return PRIVATE
            news = self.briefing()
            return Reply(news.say.removeprefix("Good morning. "), "happy", 0.5) if news else Reply("Nothing is planned, as far as I know.", "relieved", 0.4)
        if re.fullmatch(r"(i'm |i am )?(so |really )?bored|(let's |can we |do you want to )?play (a |some )?games?( with me)?|(what|which) games (can|do) you (play|know|have)|entertain me", t):
            some = self.rng.sample(["trivia", "guess my number", "tell me a riddle", "rock paper scissors", "memory game", "quiz me on maths", "would you rather"], 3)
            return Reply(f"Let's play! Say, {', '.join(some[:2])} or {some[2]}.", "excited", 0.6)
        if re.fullmatch(r"are you (there|listening|awake|up)|((can|do) you )?hear me|(hello )?anybody there|you there", t):
            return Reply("I'm here.", "happy", 0.5)
        if re.fullmatch(r"are you (online|connected|on the internet)|do (you|we) have (the )?(internet|wi-? ?fi)|is the (internet|wi-? ?fi) (working|on)", t):
            on = _address()
            return Reply("I'm on a network, but I can't promise it reaches the internet." if on else "No, I'm offline. I can still do most things.", "happy" if on else "worried", 0.4)
        if re.fullmatch(r"(what's|what is|tell me) your (ip|network|web)( address)?( address)?", t):
            on = _address()
            return Reply(f"It's {on.replace('.', ' dot ')}." if on else "I'm not on a network right now.", "neutral", 0.4)
        if about := re.fullmatch(r"(?:what's|what is|where's|where is|when's|when is|who's|who is|what did i (?:say|tell you) about|do you remember) ((?:my|the|our) .+)", t):
            wanted = words(about[1])
            if known := next((f for f in reversed(self.memory["facts"]) if wanted and wanted <= words(f)), ""):
                return PRIVATE if self.memory["guest"] else Reply(f"You told me: {_yours(known)}.", "proud", 0.5)
        if re.fullmatch(r"(what (else )?can you do|help( me)?|what do you do|what can i (say|ask)( you)?|what are your (features|skills))", t):
            return Reply("Lots, even offline. Timers, alarms, reminders, lists, notes, focus time, maths, conversions, dates, sounds, stories, jokes and games. "
                         "Try, " + listed(self.rng.sample(["tell me a joke", "play trivia", "guess my number", "start a focus session", "add milk to my shopping list", "what's 15 percent of 80",
                                                               "remind me to stretch every hour", "I put my keys in the drawer", "tell me a story", "what time is it in Tokyo"], 3)) + ".", "proud", 0.5)
        if re.fullmatch(r"(answer|ask) (my |the )?(saved|old|earlier) questions?|what did i ask( you)?( earlier)?", t):
            saved = self.memory["later"]
            if not saved:
                return Reply("There are no saved questions.", "neutral", 0.3)
            if t.startswith("what"):
                return PRIVATE if self.memory["guest"] else Reply("You asked: " + " ".join(q.rstrip("?.") + "?" for q in saved), "thinking", 0.4)
            self.memory["later"] = []
            return Reply("", do="run", steps=tuple(saved))

    # --- when Claude can't be reached ---
    def chat(self, said):
        """Small talk it can manage alone, or None."""
        t = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9' ]", " ", self._raw(said))).strip()
        if HARM.search(t):
            return HELP
        for pattern, (words, feeling) in knowledge.CHAT.items():
            if re.fullmatch(pattern, t):
                return Reply(words, feeling, 0.5)

    def offline(self, said, why=ONLINE):
        """The best answer without Claude."""
        if reply := self.chat(said):
            return reply
        t = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9' ]", " ", self._raw(said))).strip()
        near = get_close_matches(t, EXAMPLES, 1, 0.78)
        if near and near[0] != t:
            self.unsure = lambda: Reply("", do="run", steps=(near[0],))
            return Reply(f"Did you mean, {near[0]}?", "curious", 0.4)
        if len(t.split()) < 3:
            return Reply("I didn't catch that. Could you say it another way?", "confused", 0.4)
        if self.memory["guest"]:
            return Reply(why, "embarrassed", 0.4)
        self.memory["later"] = [*[q for q in self.memory["later"] if q != said], said][-10:]
        return Reply(f"{why} I've saved it, so later you can say, answer my saved questions.", "embarrassed", 0.4)


SMALL_WORDS = {*understand.SMALL, "couple"}
EXAMPLES = ("what time is it", "what day is it", "roll the dice", "flip a coin", "tell me a joke", "tell me a story", "tell me a riddle", "play trivia", "guess your number", "rock paper scissors",
            "start a focus session", "stop focusing", "go to sleep", "good night", "volume up", "volume down", "mic off", "cancel the timer", "what can you do", "what's my alarm", "cancel my alarm",
            "what's on my to-do list", "read my notes", "what are my reminders", "start a stopwatch", "tell me a fun fact", "say that again", "be quiet for an hour", "shut down", "what do you know about me",
            "how are my habits", "play rain", "whisper", "breathing exercise", "memory game", "what's the weather")


def _age(m, today):
    month, day = m["dates"]["my birthday"][:2]
    return today.year - m["born"] - ((today.month, today.day) < (month, day))


def _address():
    """This robot's address on the network, or "" when it isn't on one. Nothing is sent."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
    except OSError:
        return ""


def _count(n, one, many):
    return f"{n} {one if n == 1 else many}"


def _first(text):
    return text[:1].upper() + text[1:]


def _yours(text):
    """ "my keys" said back to you is "your keys"."""
    return re.sub(r"\b(my|our|mine|i'm|i|me)\b", lambda f: {"my": "your", "our": "your", "mine": "yours", "i'm": "you're"}.get(f[1], "you"), text)


def _at(clock):
    return clock_name(datetime.fromisoformat("2000-01-01 " + clock))


def _each(gap):
    if isinstance(gap, str) and gap[6:]:
        days = {"01234": "weekday"}.get(gap[6:]) or listed(understand.DAYS[int(d)].capitalize() for d in gap[6:])
        return f"{days} at {_at(gap[:5])}"
    return re.sub(r"^1 (\w+)$", r"\1", spoken(gap)) if not isinstance(gap, str) else "day at " + _at(gap)


def _money(x):
    return f"{x:,.2f}".removesuffix(".00")


def _cased(text, said):
    """The same words with the capitals you used."""
    found = re.search(re.escape(text), said, re.I)
    return found[0] if found else text


def _plural(unit, n):
    if " per " in unit or unit in ("mph", "kph", "km/h", "m/s"):
        return {"kph": "kilometers per hour", "km/h": "kilometers per hour", "mph": "miles per hour", "m/s": "meters per second"}.get(unit, unit)
    if unit in ("feet", "foot"):
        return "foot" if n == 1 else "feet"
    if unit in ("inch", "inches"):
        return "inch" if n == 1 else "inches"
    return unit if n == 1 and not unit.endswith("s") else unit[:-1] if n == 1 else unit if unit.endswith("s") else unit + "s"


def _zone(place):
    place = re.sub(r"^the ", "", place)
    for zone, names in knowledge.ZONES.items():
        if place in names.split(", "):
            return zone
    return next((z for z in sorted(available_timezones()) if "/" in z and not z.startswith(("Etc", "SystemV")) and z.split("/")[-1].replace("_", " ").lower() == place), None)


def _streak(days, today):
    done = {date.fromisoformat(d) for d in days}
    at = today if today in done else today - timedelta(1)
    n = 0
    while at in done:
        n, at = n + 1, at - timedelta(1)
    return n
