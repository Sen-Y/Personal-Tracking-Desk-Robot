"""What Rocky says when it can't do something: write it on the update list, and offer the nearest thing it can do."""
import difflib
import re

from rocky_voice.reply import Reply

# Orders for something in the world. Rocky has no way to do these, with or without internet.
ORDER = re.compile(r"^(?:(?:please|go|now|just) )*(?:play|turn (?:on|off|up|down)|switch (?:on|off)|dim|open|close|call|phone|ring|text|message|whatsapp|send|order|buy|book|print|scan|record|film|take|snap|"
                   r"connect|pair|control|lock|unlock|watch|navigate|drive|walk|come|bring|get me|fetch|clean|cook|make me|pick up|carry|dance|sing|hum|whistle|charge|post|tweet|pay|download|install|find my|"
                   r"start|stop|set|show me|put on|disable|enable|move|dial|facetime|skip|pause|resume|change)\b ?(.+)?$")
# These need Claude, but Rocky can do them once it's back online.
CLAUDE = re.compile(r"\b(?:e-?mails?|mail|inbox|calendar|events?|meeting|appointment|search|look up|google|news|translate|recipe|poem|write|explain|think|quiz|song lyrics|draft|find out|story)\b")
QUESTION = re.compile(r"^(?:who|whose|what|when|where|which|why|how|is|are|am|was|were|do|does|did|can|could|should|would|will|has|have|tell me|explain|describe|define|give me|write|translate|"
                      r"search|look up|google|find out|help me|summarize|compare|list|name|draft|read|check|think|quiz|add|cancel|reschedule|plan|suggest|recommend)\b")
INSTEAD = [
    (r"\b(?:music|songs?|spotify|playlist|album|radio|podcast|youtube|band|audiobook)\b|^play\b", "I can play rain, the ocean, a fireplace or a cafe instead"),
    (r"\b(?:lights?|lamp|plug|heater|heating|fan|tv|television|thermostat|air ?con|ac|door|blinds|curtains|vacuum|oven|kettle|coffee)\b", "I can remind you to do it. Say, remind me in ten minutes"),
    (r"^(?:call|phone|ring|text|message|whatsapp|send|dial|facetime)\b", "I can remind you to do it. Say, remind me, and when"),
    (r"\b(?:photo|picture|selfie|video|film|record|screenshot)\b", "I can see that you're there, but I never save pictures"),
    (r"^(?:order|buy|get me|bring|fetch|book|pay)\b", "I can put it on your list. Say, add it to my list, with its name"),
    (r"\b(?:walk|drive|come|dance|carry|jump|move)\b", "I can turn my head and pull faces. Say, look left, or make a silly face"),
    (r"\b(?:sing|hum|whistle)\b", "I can play a little tune. Say, play a song"),
]


def order(t):
    """Is this an order for something Rocky has no way to do?"""
    return bool(ORDER.match(t)) and not CLAUDE.search(t) and len(t.split()) > 1


def question(t, said):
    return bool(QUESTION.match(t) or CLAUDE.search(t)) or said.strip().endswith("?")


def instead(t):
    return next((words for pattern, words in INSTEAD if re.search(pattern, t)), "")


def write_down(t, wishes, soon):
    """Add it to the update list. `soon` is whether Claude will look for another way later."""
    try:
        wish = wishes.add(t)
    except ValueError:
        return Reply("I can't do that, and my update list is full.", "embarrassed", 0.5)
    other = instead(t)
    if other and not wish.get("instead"):
        with wishes.lock:                   # still worth a proper search later, so not marked as looked at
            wish["instead"] = other
            wishes._save()
    again = wish.get("times", 1) > 1
    words = "I still can't do that, but I've noted that you asked again." if again else "I can't do that yet, so I put it on my update list."
    known = wish.get("instead")
    return Reply(words + (f" For now: {known.rstrip('.')}." if known else " I'll look for another way when I'm online." if soon else ""), "embarrassed", 0.5)


# Said clearly, these always work. Offline hearing sometimes gets them nearly right, such as "rolla died".
PHRASES = ["roll a die", "roll two dice", "flip a coin", "what time is it", "what day is it", "volume up", "volume down", "go to sleep", "stop following me", "follow me",
           "what's on my list", "what are my reminders", "what's on your update list", "tell me a joke", "tell me a story", "tell me a fact", "what can you do", "cancel the timer", "how long is left",
           "start a stopwatch", "stop the stopwatch", "start a focus session", "rock paper scissors", "magic eight ball", "what's the weather", "can you see me", "look left", "look right",
           "look up", "look down", "look straight ahead", "stop moving", "what's turned off", "show the clock", "show your face", "what's my name", "what's your name", "make it brighter",
           "make it dimmer", "system status", "when is my alarm", "cancel my alarm", "how are you", "be quiet", "you can talk again", "play rain", "snooze"]


def nearest(t, switches):
    """The command this almost certainly was, or None. "On" is never mistaken for "off"."""
    squash = lambda text: re.sub(r"[^a-z0-9]", "", text)
    ways = {w for w in ("on", "off", "up", "down", "left", "right", "start", "stop") if re.search(rf"\b{w}\b", t)}
    options = PHRASES + [f"turn {way} the {name}" for way in ("on", "off") for name in switches]
    best, score = None, 0.0
    for phrase in options:
        if abs(len(phrase) - len(t)) > 4 or {w for w in ("on", "off", "up", "down", "left", "right", "start", "stop") if re.search(rf"\b{w}\b", phrase)} != ways:
            continue
        k = difflib.SequenceMatcher(None, squash(t), squash(phrase)).ratio()
        if k > score:
            best, score = phrase, k
    return best if score >= (0.85 if len(t) >= 9 else 0.9) else None
