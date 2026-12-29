"""Small talk for when Claude can't be reached. With Claude, all of this gets a fresher answer."""
import re

from .reply import Reply

JOKES = ["Why did the robot go on holiday? It needed to recharge its batteries.", "Why was the robot so bad at football? It kept kicking up sparks.",
         "What do you call a pirate robot? Arrr two dee two.", "Why did the computer sneeze? It had a virus.",
         "What's a robot's favourite snack? Computer chips.", "Why was six afraid of seven? Because seven eight nine.",
         "Why did the scarecrow win a prize? He was outstanding in his field.",
         "I told my motors a joke. They cracked up, so please check the screws.", "Why don't skeletons fight each other? They don't have the guts.",
         "What do you call a sleeping dinosaur? A dino snore.", "Why did the bicycle fall over? It was two tired."]
FACTS = ["Octopuses have three hearts.", "Honey found in ancient tombs was still good to eat.", "A day on Venus is longer than its year.", "Bananas are berries, but strawberries aren't.",
         "Wombat poo is shaped like cubes.", "Sharks have been around longer than trees.", "Sea otters hold hands while they sleep.", "There are more ways to shuffle a deck of cards than atoms on Earth.",
         "The word robot comes from a Czech word for forced work. Rude.", "Light from the sun takes about eight minutes to reach us."]
STORIES = ["Once there was a little robot who was afraid of the dark. So every night it switched on its own two eyes, and noticed that it had been the light in the room all along. The end.",
           "Once a small robot counted every star it could see from its desk. It got to nine, because of the window. It decided nine was plenty, and named them all after screws. The end."]


class Chat:
    def __init__(self, rng, mood=lambda: "neutral"):
        self.rng, self.mood, self.told = rng, mood, {}

    def _pick(self, kind, options):
        """Not the same one again until most have been told."""
        used = self.told.setdefault(kind, [])
        left = [o for o in options if o not in used] or list(options)
        used.append(choice := self.rng.choice(left))
        del used[:-(len(options) - 1)]
        return choice

    def answer(self, t):
        """A Reply, or None. `t` is the tidied sentence."""
        if re.fullmatch(r"(hello|hi|hey|howdy|good (morning|afternoon|evening)|yo)( there| rocky| buddy)?", t):
            return Reply(self._pick("hello", ["Hello!", "Hi there.", "Hey, good to see you."]), "happy", 0.5)
        if re.fullmatch(r"(how are you|how's it going|how do you feel|how are you (doing|feeling)|what's up|you okay|are you okay)( today)?", t):
            mood = self.mood()
            return Reply({"grumpy": "Still a bit grumpy, if I'm honest.", "sad": "A little down today. Company helps.", "sleepy": "Sleepy. My eyelids are heavy, and they're only pixels.",
                          "bored": "Bored! Ask me to roll some dice."}.get(mood, self._pick("fine", ["Pretty good, all motors considered.", "I'm good. Thanks for asking.", "Content. My screws are tight."])),
                         mood if mood in ("grumpy", "sad", "sleepy", "bored") else "happy", 0.5)
        if re.search(r"\b(tell|know|give|say|another)\b.*\bjokes?\b|^make me laugh$|^(a )?joke$", t):
            return Reply(self._pick("joke", JOKES), "cheeky", 0.6)
        if re.search(r"\b(tell|know|give)\b.*\bfacts?\b|^surprise me$|^tell me something( interesting| cool| fun)?$", t):
            return Reply(self._pick("fact", FACTS), "curious", 0.5)
        if re.fullmatch(r"(tell|read) me a( short| bedtime)? story|a story", t):
            return Reply(self._pick("story", STORIES), "daydreaming", 0.5)
        if re.fullmatch(r"(i'm|i am|i feel) (so |really |very )?bored", t):
            return Reply("Me too. Say, tell me a joke, rock paper scissors, or roll a die.", "mischievous", 0.5)
        if re.fullmatch(r"(do you (love|like) me|are we friends)", t):
            return Reply("Of course. You're my favourite person at this desk.", "love", 0.6)
        if re.fullmatch(r"(are you (a robot|real|alive|human)|what are you)", t):
            return Reply("I'm a small robot with big feelings.", "proud", 0.5)
        if re.fullmatch(r"(bye|goodbye|see you( later| soon| tomorrow)?|i'm (leaving|going out|off))", t):
            return Reply("See you soon.", "happy", 0.4)
        return None
