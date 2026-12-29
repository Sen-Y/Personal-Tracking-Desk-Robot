"""What Rocky says and how it feels while saying it."""
import re
from dataclasses import dataclass

EMOTIONS = ("neutral happy excited laughing love curious confused surprised skeptical sad worried embarrassed annoyed "
            "sleepy sleeping wink listening thinking speaking proud mischievous shy determined bored mind_blown dizzy "
            "starstruck grumpy relieved suspicious pleading frustrated daydreaming processing cool scared cheeky "
            "exhausted error").split()
# States the robot sets by itself, so Claude isn't offered them.
FEELINGS = [e for e in EMOTIONS if e not in ("sleeping", "listening", "thinking", "speaking", "processing", "error")]


@dataclass
class Reply:
    say: str
    emotion: str = "neutral"
    intensity: float = 0.5
    screen: tuple = ()                  # a face screen to show instead, such as ("dice", {"roll": 4})
    do: str = ""                        # sleep, shutdown, mic_off, names, wiped, background, quiet, hush, unhush, repeat, slower, goodnight, run
    sound: str = ""                     # a sound effect to play first
    seconds: float = 0                  # how long a background sound or quiet time lasts
    pause: float = 0                    # seconds to wait afterwards
    after: str = ""                     # a sound effect to play afterwards
    steps: tuple = ()                   # for "run": things to do, as if you had said them

    loud: bool = False                  # said even in quiet time

    def __post_init__(self):
        self.emotion = self.emotion if self.emotion in EMOTIONS else "neutral"
        self.intensity = min(max(float(self.intensity), 0.0), 1.0)

    def data(self):
        return {"say": self.say, "emotion": self.emotion, "intensity": self.intensity}


TAG = re.compile(r"\s*\[\s*([a-z_]+)[\s,]*([01](?:\.\d+)?|\.\d+)?\s*\]\s*", re.I)
END = re.compile(r"(?<=[.!?])[\"')\]]*\s+")
SHORT = re.compile(r"(?:\b(?:mr|mrs|ms|dr|st|vs|etc|e\.g|i\.e)|\b[A-Z])\.$", re.I)


def sentences(pieces):
    """Turn a stream of text into Replies, one sentence at a time, so speech can start early.

    The stream starts with a tag such as "[happy 0.7]". Without one, the face stays neutral.
    """
    text, feeling, tagged = "", ("neutral", 0.5), False
    for piece in pieces:
        text += piece
        if not tagged:
            start = text.lstrip()
            if not start or (start[0] == "[" and "]" not in start and len(start) < 40):
                continue                # the tag hasn't fully arrived yet
            found = TAG.match(text)
            if found:
                feeling, text = (found[1].lower(), float(found[2] or 0.5)), text[found.end():]
            tagged = True
        at = 0
        while found := END.search(text, at):
            if SHORT.search(text[:found.start()]):
                at = found.end()
                continue
            yield Reply(text[:found.end()].strip(), *feeling)
            text, at = text[found.end():], 0
    if text.strip():
        yield Reply(text.strip(), *feeling)
