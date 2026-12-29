"""What each thing that happens does to Rocky's feelings, and which faces it can bring out.

Each face has a weight, worked out from the mood `m`, so the same event looks different on a good
day, a tired evening, or with somebody Rocky hardly knows. Edit these freely.
"""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Reaction:
    why: str                        # shown in the monitor's log
    faces: dict                     # face: weight, a number or a function of the mood
    seconds: float = 3.0
    cheer: float = 0.0              # how much it changes the mood
    energy: float = 0.0
    upset: float = 0.0
    rest: float = 20.0              # seconds before this can show again


REACTIONS = {
    # --- what the camera sees ---
    "hello": Reaction("you're here", {"happy": 2, "curious": lambda m: 2 - 2 * m.bond, "shy": lambda m: 2 - 3 * m.bond}, cheer=0.15),
    "back": Reaction("you came back", {"happy": 2, "wink": lambda m: m.playful, "relieved": 0.5}, 2.5, cheer=0.08, rest=300),
    "welcome_back": Reaction("you've been gone a while", {"excited": lambda m: 3 * m.energy, "happy": 2, "relieved": 1}, 4, cheer=0.25, energy=0.15),
    "missed_you": Reaction("you were gone for hours", {"love": lambda m: 3 * m.bond, "starstruck": lambda m: m.bond + m.playful, "excited": 2,
                                                       "pleading": lambda m: 2 * m.sensitive}, 5, cheer=0.4, energy=0.25),
    "good_morning": Reaction("it's the first time I see you today", {"excited": lambda m: 2 * m.energy, "happy": 2, "sleepy": lambda m: 2 - 2 * m.energy}, 4, cheer=0.25, energy=0.2),
    "left": Reaction("you left", {"sad": lambda m: 2 * m.sensitive, "curious": 1, "worried": lambda m: m.bond}, 3.5, cheer=-0.08, rest=600),
    "close": Reaction("you came really close", {"shy": lambda m: 2 - m.bond, "surprised": 1.5, "cheeky": lambda m: 2 * m.playful * m.bond}, 3, energy=0.1, rest=45),
    "peekaboo": Reaction("peekaboo", {"laughing": 3, "surprised": 1, "excited": 1}, 3, cheer=0.3, energy=0.2, rest=8),
    "company": Reaction("somebody else is here", {"curious": 2, "shy": lambda m: 1.5 * m.sensitive, "suspicious": lambda m: m.playful}, 4, energy=0.1, rest=600),
    "late": Reaction("it's very late and you're still up", {"worried": 2, "sleepy": 2, "skeptical": lambda m: m.playful}, 5, energy=-0.1, rest=3600),
    # --- what you say ---
    "praise": Reaction("you said something nice", {"proud": 2, "embarrassed": lambda m: 2 * m.sensitive, "love": lambda m: 2 * m.bond, "starstruck": 0.5}, 3.5, cheer=0.35, upset=-0.4, rest=4),
    "insult": Reaction("that hurt", {"sad": lambda m: 2 * m.sensitive, "annoyed": lambda m: 1 + 2 * m.upset, "grumpy": lambda m: 3 * m.upset, "pleading": lambda m: m.sensitive * (1 - m.upset)}, 4, cheer=-0.3, upset=0.35, rest=4),
    "sorry": Reaction("you said sorry", {"relieved": 2, "happy": 1, "skeptical": lambda m: 3 * max(0, m.upset - 0.5)}, 3.5, cheer=0.2, upset=-0.6, rest=4),
    "thanks": Reaction("you said thanks", {"happy": 2, "proud": 1, "wink": lambda m: m.playful}, 2.5, cheer=0.15, upset=-0.15, rest=4),
    "funny": Reaction("you laughed", {"laughing": 2, "cheeky": lambda m: 2 * m.playful}, 3, cheer=0.25, energy=0.1, rest=8),
    "sad_news": Reaction("you sound down", {"worried": 2, "pleading": 1, "sad": 1}, 5, cheer=-0.05, upset=-0.5, rest=20),
    "good_news": Reaction("you sound happy", {"excited": 2, "starstruck": 1, "proud": lambda m: 2 * m.bond}, 4, cheer=0.3, energy=0.15, rest=20),
    # --- what Rocky's jobs bring ---
    "confusing": Reaction("I didn't get that", {"confused": 3, "embarrassed": 1}, 3, cheer=-0.03, rest=4),
    "broken": Reaction("something isn't working", {"frustrated": 2, "worried": 1, "confused": 1}, 4, cheer=-0.1, upset=0.1, rest=600),
    "finished": Reaction("a job is done", {"proud": 2, "happy": 1, "relieved": 1}, 3, cheer=0.1, rest=20),
    "woken": Reaction("I was asleep!", {"grumpy": lambda m: 2 - 2 * m.energy, "sleepy": 2, "surprised": 0.5}, 3.5, upset=0.08, rest=60),
}

# Little things Rocky does by itself while you're around, so it never just stares.
MOMENTS = {
    "wink": lambda m: m.playful * max(0, m.cheer),
    "cheeky": lambda m: m.playful * max(0, m.cheer),
    "happy": lambda m: 0.6 + max(0, m.cheer),
    "curious": lambda m: 1.2,
    "mischievous": lambda m: m.playful * m.energy,
    "thinking": lambda m: 0.5,
    "daydreaming": lambda m: 0.5 + m.boredom,
    "bored": lambda m: 3 * max(0, m.boredom - 0.4),
    "exhausted": lambda m: 2 * max(0, 0.45 - m.energy),
    "sleepy": lambda m: 3 * max(0, 0.45 - m.energy),
    "annoyed": lambda m: 2 * m.upset,
    "love": lambda m: 0.5 * m.bond * max(0, m.cheer),
}

NOT = r"(?:not|never|isn't|aren't|don't|didn't|wasn't)\s+(?:\w+\s+){0,2}"
HEARD = [                           # first match wins
    ("sorry", r"\b(?:i'?m|i am|we'?re) (?:so |really |very )?sorry\b(?!,? (?:but|what|could|can|i didn))|\bmy apologies\b|\bi apologi[sz]e\b"),
    ("insult", r"\b(?:you'?re|you are|you) (?:\w+ )?(?:stupid|dumb|useless|annoying|ugly|an idiot|terrible|the worst|bad robot)\b|\bi hate you\b|\bbad (?:robot|rocky)\b|\bshut up\b|"
               r"\b(?:you'?re|you are) not (?:\w+ )?(?:smart|good|cute|funny|helpful)\b|\bi don'?t (?:like|love) you\b"),
    ("praise", r"\b(?:you'?re|you are) (?:\w+ ){0,2}(?:cute|awesome|amazing|the best|smart|great|adorable|good|funny|sweet|helpful|cool)\b|\bi (?:\w+ )?love you\b|\bgood (?:job|robot|boy|girl|work)\b|\bwell done\b|\bnice (?:job|work|one)\b"),
    ("thanks", r"\b(?:thanks|thank you|thx|appreciate it)\b"),
    ("sad_news", r"\b(?:i'?m|i am|i feel|feeling) (?:\w+ ){0,2}(?:sad|down|upset|depressed|stressed|lonely|awful|terrible|exhausted|heartbroken)\b|\b(?:bad|rough|awful|terrible) day\b|\bi failed\b"),
    ("good_news", r"\bi (?:just )?(?:passed|won|got the job|got in|did it|aced)\b|\b(?:great|good|amazing) news\b|\b(?:i'?m|i am) (?:so |really |very )?(?:happy|excited)\b"),
    ("funny", r"\b(?:haha+|hahaha|lol|that'?s (?:so |really )?(?:funny|hilarious))\b"),
]
HEARD = [(name, re.compile(pattern, re.I)) for name, pattern in HEARD]
DENIED = re.compile(NOT + r"(?:cute|awesome|amazing|the best|smart|great|adorable|good|funny|sweet|helpful|cool|sad|down|upset|stressed|happy|excited)\b", re.I)


def meaning(text):
    """Which event a sentence is, or None. Free, instant and offline."""
    text = text.replace("\u2019", "'")
    for name, pattern in HEARD:
        if pattern.search(text) and not (name in ("praise", "sad_news", "good_news", "funny") and DENIED.search(text)):
            return name
    return None
