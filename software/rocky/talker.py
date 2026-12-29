"""Joins the voice to everything else: your words, Rocky's mood, the tools and the shared face.

Works the same with a microphone and speaker (`aloud`) or with typed words only.
All talking happens on one thread. Other threads hand it things to say with `announce` and `typed`.
"""
import queue
import re
import time

from rocky_voice.ears import without_name
from rocky_voice.face import RealFace
from rocky_voice.offline import HELP
from rocky_voice.net import net
from rocky_voice.reply import Reply
from rocky_voice.robot import ASLEEP, AWAKE, MIC_OFF, NOTHING, Robot
from rocky_voice.skills import tidy
from rocky_voice.voice import Silent
from robot_face.faces import FACES

from . import cant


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
        self.errands = queue.Queue()        # jobs for the talking thread, such as a question kept from earlier
        self.busy, self._noticed = False, None
        self.brain.offline = self._offline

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

    def hush_until_told(self, on):
        """The voice switch."""
        self.voice_off, self.quiet_until = not on, 0

    def reachable(self):
        return self.brain.ready() and net.up("claude")

    # --- talking ----------------------------------------------------------------------
    def speak(self, replies, keep=False, thinking=False, loud=False):
        read = not self.aloud or (self.quiet() and not loud)        # you read it instead of hearing it
        said = super().speak(replies, keep, thinking, loud)
        words = " ".join(r.say for r in said if r.say)
        if words:
            self.rocky.chat.append((self.memory["name"], words))
        if self.stop.is_set():
            self.rocky.toolbox.answer("no")
            self.skills.unsure = self.skills.then = None # never take a later yes for a question that was cut off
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
            self._noticed, wishes = noticed, self.rocky.wishes
            known = {id(w): w.get("times", 1) for w in wishes.items}
            answered = self.brain.history[-1:]
            super().hear(text)
            if self.brain.history[-1:] != answered and self.brain.history:      # Claude found another way: keep it with the wish
                words = re.sub(r"^\[.*?\] ", "", self.brain.history[-1]["content"])
                for w in wishes.items:
                    if known.get(id(w)) != w.get("times", 1):
                        wishes.note(w, words)

    def without_brain(self, text, nearest=True):
        if nearest and self.reachable():
            return None
        t, wishes, chat = tidy(text), self.rocky.wishes, self.skills.chat(text)
        if chat is HELP:                                # nothing may come before this one
            return HELP
        if reply := self.rocky.smalltalk.answer(t) or (not self._noticed and chat):
            return reply
        if nearest and (command := cant.nearest(t, self.rocky.switches.all)):
            if reply := self.skills.answer(command) or self.rocky.smalltalk.answer(command):
                return reply
        if self._noticed:
            return NOTHING                              # the face has already reacted
        ready = self.brain.ready()
        if cant.order(t):
            return cant.write_down(t, wishes, soon=ready)
        if not ready:
            return None                                 # says that the key is missing
        if cant.question(t, text) and not self.memory["guest"]:
            wishes.later(text)
            return Reply("I need the internet for that. I'll answer as soon as I'm back online." if net.allowed else
                         "I'm in offline mode, so I'll keep that question until you say, go online.", "thinking", 0.5)
        return Reply("I can only do simple things until I'm back online.", "shy", 0.4)

    def answer_later(self, question):
        """On the talking thread: a question that had to wait for the internet."""
        self.busy = True
        try:
            self.speak([Reply(f"I'm back online. You asked me: {question.rstrip('.?!')}.", "excited", 0.5)])
            if not self.stop.is_set():
                self.speak(self.brain.ask(question), thinking=True)
        finally:
            self.busy = False

    def _offline(self, question, why=""):
        """What the brain says when it can't reach Claude."""
        if why:                                         # no key, so waiting for the internet won't help
            return self.skills.offline(question, why)
        return self.without_brain(question, nearest=False) or Reply("I can't reach the internet right now.", "worried", 0.5)

    def with_you(self):
        with self.face.lock:
            face, tracker = self.rocky.face, self.rocky.tracker
            here = self.rocky.mind.present or bool(tracker.camera_problem) or not tracker.watching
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
                self.rocky.wishes.forget_questions()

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
        elif not self.errands.empty() and not self.face.ringing():
            self.errands.get()()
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
