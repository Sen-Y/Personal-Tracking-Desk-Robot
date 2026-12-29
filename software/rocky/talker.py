"""Joins the voice to everything else: your words, Rocky's mood, the tools and the shared face.

Works the same with a microphone and speaker (`aloud`) or with typed words only.
All talking happens on one thread. Other threads hand it things to say with `announce` and `typed`.
"""
import queue
import time

from rocky_voice.ears import without_name
from rocky_voice.face import RealFace
from rocky_voice.offline import HELP
from rocky_voice.reply import Reply
from rocky_voice.robot import ASLEEP, AWAKE, MIC_OFF, Robot
from rocky_voice.voice import Silent
from robot_face.faces import FACES


class SharedFace(RealFace):
    """The voice's link to the one face that everything shares.

    Rocky's ears being closed doesn't close its eyes: it keeps looking at you until it is told to sleep.
    """
    def __init__(self, tracker):
        self.face, self.lock = tracker.face, tracker.lock
        self.held = False               # leave whatever is showing alone, such as a card

    def show(self, name, seconds=None, **data):
        if self.held:
            return
        if name == "listening":         # "ready to listen" isn't a reason to hide its mood or the clock
            return
        self._do("show", name, seconds=5 if name == "mic_off" else seconds, **data)

    def sleep(self):
        self.rest()

    def linger(self, seconds):
        """Keep the last expression for a moment, then go back to resting."""
        with self.lock:
            if self.held or self.face.free:
                return
            if self.face.name in FACES:
                self.face.show(self.face.name, seconds=seconds)
            else:                       # a timer or dice: keep it going without starting again
                self.face._until = self.face.clock() + seconds

    def rest(self):
        if not self.held:
            self._do("rest")


class NoVoice:
    def make(self, text, keep=False):
        return None, 0


class Talker(Robot):
    def __init__(self, rocky, memory, skills, brain, voice=None, speaker=None, **parts):
        self.rocky, self.aloud = rocky, bool(voice)
        super().__init__(memory, skills, brain, voice or NoVoice(), speaker or Silent(None), SharedFace(rocky.tracker), clock=rocky.tracker.clock, **parts)
        self.inbox, self.news = queue.Queue(maxsize=5), queue.Queue()
        self.busy, self.noticed = False, None

    # --- from other threads -------------------------------------------------------
    def typed(self, text):
        self.inbox.put_nowait(text)

    def announce(self, words, feeling, loud=False):
        """Say something while its card stays on the screen. Only `loud` ones are said during quiet time."""
        self.news.put((words, feeling, loud))

    def press(self, key):
        if key == "" and not self.aloud and self.face.ringing():
            self.face.stop_alarm()
            return
        if key == "m" and not self.aloud:
            return
        if key == "" and self.state == MIC_OFF and not self.face.ringing():
            return                      # only the microphone switch may turn it back on
        super().press(key)

    # --- talking ----------------------------------------------------------------------
    def speak(self, replies, keep=False, thinking=False, loud=False):
        read = not self.aloud or (self.quiet() and not loud)        # you read it instead of hearing it
        said = super().speak(replies, keep, thinking, loud)
        words = " ".join(r.say for r in said if r.say)
        if words:
            self.rocky.chat.append((self.memory["name"], words))
        if self.stop.is_set():
            self.rocky.toolbox.answer("no")             # never take a later yes for a question that was cut off
        if said:
            with self.face.lock:
                self.rocky.mind.said(said[0].emotion, said[0].intensity)
            pause = 5 if said[-1].screen else 1.5
            self.face.linger(max(pause, 3, len(words) / 14) if read else pause)
        else:
            self.face.rest()
        return said

    def hear(self, text):
        self.busy = True
        try:
            self._hear(text)
        finally:
            self.busy = False

    def _hear(self, text):
        self.rocky.chat.append(("You", text))
        box, plain = self.rocky.toolbox, without_name(text, self.memory.names)
        self.face.rest()                    # done with the last answer, so it can react to this
        with self.face.lock:
            noticed = self.rocky.mind.heard(plain)
        if done := box.answer(plain):
            self.brain.remember(plain, done)
            self.speak([Reply(done, "worried" if "didn't work" in done else "relieved" if done.startswith("Okay") else "proud", 0.5)])
        elif plain.lower().strip(" .!") in ("new conversation", "start a new conversation"):
            self.brain.history = []
            box.new_conversation()
            self.speak([Reply("Okay, fresh start.", "relieved", 0.4)])
        else:
            self.noticed = noticed
            super().hear(text)

    def _ask(self, text):
        if self.noticed and not self.brain.ready() and self.skills.chat(text) is not HELP:
            self.last_seen = self.clock()               # no Claude key, but the face has already reacted
        else:
            super()._ask(text)

    def with_you(self):
        with self.face.lock:
            face = self.rocky.face
            here = self.rocky.mind.present or bool(self.rocky.tracker.camera_problem)
            return super().with_you() and here and not face.ringing and not face.settings.bedtime(face.wall())

    def _do(self, what):
        if what == "sleep":
            super()._do(what)
            with self.face.lock:
                self.rocky.dozing = False
                self.face.face.sleep()
        else:
            super()._do(what)
            if what == "wiped":
                self.rocky.toolbox.new_conversation()

    # --- every moment -------------------------------------------------------------------
    def tick(self):
        if self.state == AWAKE and self.face.face.asleep:       # put to sleep from the page, or it's bedtime
            self.state = ASLEEP
        if self.listener and self.listener.talking and self.state == AWAKE:
            with self.face.lock:
                if self.face.face.free or self.face.face.name == "listening":
                    self.face.face.show("listening", seconds=1)
        else:
            self._say_news()
        if not self.inbox.empty():
            self.hear(self.inbox.get())
        super().tick()

    def _say_news(self):
        if self.news.empty() or self.face.ringing():
            return
        words, feeling, loud = self.news.get()
        self.face.held = True
        try:
            self.speak([Reply(words, feeling, 0.5)], loud=loud)
        finally:
            self.face.held = False

    def _alarm(self):
        if self.aloud:                  # otherwise the screen rings by itself, until pressed
            super()._alarm()

    def run(self):
        """The whole conversation, until told to stop."""
        if self.aloud:
            self.listen()
        while self.running.is_set():
            self.tick()
            time.sleep(0.05)

    @property
    def ears(self):
        if not self.aloud:
            return None
        return {ASLEEP: "Waiting for “hey Rocky”".replace("Rocky", self.memory["name"]), AWAKE: "Listening", MIC_OFF: "Microphone off"}[self.state]
