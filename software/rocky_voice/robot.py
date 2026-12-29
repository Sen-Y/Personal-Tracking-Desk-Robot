"""Rocky itself: asleep, awake or with the mic off, and what happens in each."""
import queue
import re
import subprocess
import threading
import time

import numpy as np

from . import config
from .ears import without_name
from .reply import Reply
from .robotize import robotize
from .sounds import FEELING
from .voice import Silent

NOTHING = Reply("", do="nothing")        # it was dealt with, and there's nothing to say
ASLEEP, AWAKE, MIC_OFF = "asleep", "awake", "mic off"
HARDER = re.compile(r"\b(?:please )?think (?:harder|hard|carefully|deeply|more)(?: about (?:this|that|it)(?: one)?)?\b[,.:]?\s*(?:and )?", re.I)


class Robot:
    def __init__(self, memory, skills, brain, voice, speaker, face, mic=None, wake=None, listener=None, words=None, clock=time.monotonic, effects=None):
        self.memory, self.skills, self.brain, self.voice, self.speaker, self.face = memory, skills, brain, voice, speaker, face
        self.mic, self.wake, self.listener, self.words, self.clock = mic, wake, listener, words, clock
        self.state, self.last_seen, self.last_question = ASLEEP, clock(), ""
        self.last_said, self.slower = [], 1.0
        if hasattr(brain, "offline"):
            brain.offline = skills.offline
        self.stop, self.running, self.presses = threading.Event(), threading.Event(), queue.Queue()
        self.running.set()
        self.shutdown = False
        self.interrupter = None         # set up once the microphone is on
        self.watching = False           # listening for you while it talks
        self.cut_in = None              # what you said over it, waiting to be heard
        self.was_cut = False
        self.effects, self.chirped = effects, -config.CHIRP_GAP
        self.voice_off = False          # quiet until told otherwise
        self.quiet_until = 0            # no voice or noises before this, except alarms and timers
        self.background = None          # (sound name, when to end or 0)
        self.hush, self.player = threading.Event(), None
        self.took = {}                  # how long each step took last time
        self.asked_at = None

    # --- changing state -------------------------------------------------------
    def wake_up(self, greet=True):
        self.stop.clear()
        if self.state == MIC_OFF:
            if self.mic:
                self.mic.open()
            self.effect("mic_on")
        self.state, self.last_seen = AWAKE, self.clock()
        self.face.wake()
        if greet:
            self.effect("wake")
            self.speak([Reply("I'm up!", "happy", 0.6)], keep=True)
        self.face.show("listening")

    def go_to_sleep(self):
        self.state, self.cut_in, self.was_cut = ASLEEP, None, False
        self.skills.game = None
        self.face.sleep()
        self.effect("sleep")
        self._fresh()

    def mic_off(self):
        self.state, self.cut_in, self.was_cut = MIC_OFF, None, False
        if self.mic:
            self.mic.close()
        self.face.show("mic_off")
        self.effect("mic_off")

    def seen(self):
        """For the camera, later: call this while someone is there, so Rocky stays awake."""
        self.last_seen = self.clock()

    def press(self, key):
        """A key or button, from any thread. "" wakes or interrupts, "m" is the microphone switch."""
        if key == "" and self.face.ringing():
            self.stop.set()
            return
        if self.state == AWAKE:
            self.stop.set()
        if key == "" and self.background:
            self.background = None
            self.hush.set()
        self.presses.put(key)

    # --- sound effects ------------------------------------------------------------
    def effect(self, name, volume=0.7, stop=None):
        """Play one. Rocky ignores the microphone until it's over. False if it couldn't."""
        found = self.effects.get(name) if self.effects else None
        if not found or ((self.quiet() or not self.memory["sounds"]) and name not in ("alarm", "timer_done")):
            return False
        if resume := bool(self.player):
            self._pause()
        self.speaker.play(*found, self.memory["volume"] if name in ("alarm", "timer_done") else self.volume() * volume, stop or self.stop)
        if self.mic and not self.watching and self.cut_in is None:
            self._fresh()
        if resume:
            self._resume()
        return True

    def quiet(self):
        return self.voice_off or self.clock() < self.quiet_until

    def volume(self):
        """Quieter when whispering, and late at night."""
        hour, late = self.skills.wall().hour, config.LATE
        is_late = late and (late[0] <= hour or hour < late[1])
        return self.memory["volume"] * (config.WHISPER if self.memory["whisper"] else config.LATE_VOLUME if is_late else 1)

    def _resume(self):
        """Start or carry on with the background sound."""
        if self.background and self.effects and self.effects.get(self.background[0]):
            self.hush.clear()
            self.player = threading.Thread(target=self._loop, args=self.background, daemon=True)
            self.player.start()

    def _loop(self, name, end):
        sound = self.effects.get(name)
        while not self.hush.is_set() and not (end and self.clock() > end):
            self.speaker.play(*sound, self.volume() * 0.45, self.hush, mouth=False)

    def _pause(self):
        """One sound at a time: a Pi's speaker can't always share."""
        if self.player:
            self.hush.set()
            self.player.join()
            self.player = None

    # --- talking ----------------------------------------------------------------
    def speak(self, replies, keep=False, thinking=False, loud=False):
        """Say each reply. The next one is made while this one plays. Returns what was said."""
        silent = self.quiet() and not loud
        self._pause()
        self.stop.clear()
        self.voice.pace = self.memory["pace"] * self.slower
        ready, said = queue.Queue(maxsize=2), []

        def prepare():
            replies_ = iter(replies)
            try:
                for reply in replies_:
                    if self.stop.is_set():
                        break
                    sound = self.voice.make(reply.say, keep) if reply.say and not silent else None
                    if sound and sound[1]:
                        sound = robotize(*sound, self.memory["robotic"]), sound[1]
                    ready.put((reply, sound))
            except Exception as e:      # say nothing rather than stop working
                print("Couldn't speak:", type(e).__name__, e)
            finally:
                if hasattr(replies_, "close"):
                    replies_.close()    # lets the brain save what was said
                ready.put(None)

        maker = threading.Thread(target=prepare, daemon=True)
        maker.start()
        if thinking:
            self._think_aloud(ready)
        done, watcher = self._watch() if not silent else (None, None)
        while (item := ready.get()) is not None:
            reply, sound = item
            if self.stop.is_set():
                continue                # keep emptying the queue so the maker can finish
            said.append(reply)
            name, data = reply.screen or (reply.emotion, {})
            self.face.show(name, **data)
            self._before(reply, first=len(said) == 1)
            if sound:
                print(f"{self.memory['name']}: {reply.say}", flush=True)
                if self.asked_at:
                    self.took["answer"], self.asked_at = self.clock() - self.asked_at, None
                self.speaker.play(*sound, self.memory["volume"] if loud else self.volume(), self.stop)
            elif silent and reply.say:
                print(f"{self.memory['name']} (quietly): {reply.say}", flush=True)
                self.stop.wait(config.QUIET_LOOK)
            if reply.after:
                self.effect(reply.after)
            if reply.pause and not isinstance(self.speaker, Silent):
                self.stop.wait(reply.pause)
        maker.join()
        if watcher:
            done.set()
            watcher.join()
            self.watching, self.speaker.tap = False, None
        self.asked_at = None
        if self.background:
            self._resume()
        if self.cut_in is not None:     # you talked over it: keep what's coming from the microphone
            for part in (self.wake, self.listener):
                if part:
                    part.reset()
        else:
            if self.mic and self.state != MIC_OFF:
                time.sleep(config.AFTER_SPEAKING)
            self._fresh()               # throw away everything heard meanwhile: it was Rocky's own voice
        self.last_seen = self.clock()
        if any(r.say for r in said):
            self.last_said = said
        return said

    def _watch(self):
        """Listen for you while talking, and stop if you speak."""
        if not (self.interrupter and self.mic and self.state == AWAKE):
            return None, None
        done = threading.Event()
        self.interrupter.reset()
        self.watching, self.speaker.tap = True, self.interrupter.played

        def watch():
            while not done.is_set() and not self.stop.is_set():
                block = self.mic.read()
                if block is not None and self.interrupter.heard(block):
                    self.cut_in, self.was_cut = self.interrupter.audio(), True
                    self.stop.set()

        thread = threading.Thread(target=watch, daemon=True)
        thread.start()
        return done, thread

    def _own_words(self, text):
        """Did it just hear itself? Only worth asking straight after being cut off."""
        heard = re.findall(r"[a-z']+", text.lower())
        mine = set(re.findall(r"[a-z']+", " ".join(r.say for r in self.last_said).lower()))
        return len(heard) >= 3 and sum(w in mine for w in heard) >= 0.8 * len(heard)

    def _ready_to_be_interrupted(self):
        if self.interrupter or not config.INTERRUPT or not hasattr(self.speaker, "tap"):
            return
        try:
            from .interrupt import Interrupter
            self.interrupter = Interrupter()
        except Exception as e:          # it still works, you just can't talk over it
            print("Talking over Rocky is off:", type(e).__name__, e)

    def _think_aloud(self, ready):
        """A quiet sound if the answer takes a moment, until it's ready."""
        class Ready:
            is_set = staticmethod(lambda: not ready.empty() or self.stop.is_set())
        until = time.monotonic() + config.THINKING_AFTER
        while time.monotonic() < until and not Ready.is_set():
            time.sleep(0.02)
        while not Ready.is_set() and self.effect("thinking", 0.25, Ready):
            pass

    def _before(self, reply, first):
        """The sound that goes with a reply, if it has one."""
        if reply.sound and reply.do not in ("background", "goodnight"):
            self.effect(reply.sound)
        elif first and reply.intensity >= config.CHIRP_FROM and self.clock() - self.chirped >= config.CHIRP_GAP:
            if self.effect(FEELING.get(reply.emotion, ""), 0.4):
                self.chirped = self.clock()

    def _fresh(self):
        for part, forget in ((self.mic, "clear"), (self.wake, "reset"), (self.listener, "reset")):
            if part:
                getattr(part, forget)()

    def hear(self, text):
        """Something you said, as words."""
        self.last_seen = self.clock()
        named = without_name(text, self.memory.names)
        if not named.strip(" .,!?"):
            if text.strip(" .,!?"):
                self.speak([Reply("Yes?", "curious", 0.5)], keep=True)
            return
        text = named
        found = self.skills.answer(text) or self.without_brain(text)
        if found is NOTHING:
            pass
        elif found and not isinstance(found, list) and found.do in ("run", "repeat", "slower"):
            self._again(found)
        elif found:
            replies = found if isinstance(found, list) else [found]
            reply = replies[-1]
            if reply.do == "quiet":
                self.background = None
            if reply.do == "unhush":
                self.quiet_until, self.voice_off = 0, False
            self.speak(replies, loud=any(r.loud for r in replies))
            if reply.do == "hush":
                self.quiet_until = self.clock() + reply.seconds
            if reply.do == "background" or (reply.do == "goodnight" and reply.sound):
                self._pause()
                self.background = (reply.sound, self.clock() + reply.seconds if reply.seconds else 0)
                self._resume()
            self._do("sleep" if reply.do == "goodnight" else reply.do)
        else:
            self._ask(text)
        if self.state == AWAKE:
            self.face.show("listening")

    def _ask(self, text):
        """One for Claude."""
        harder = bool(HARDER.search(text))
        question = HARDER.sub("", text).strip(" ,.?!")
        if harder and len(question.split()) < 2:        # "think harder about that"
            question = self.last_question
            if not question:
                self.speak([Reply("Sure. About what?", "curious", 0.5)])
                return
        else:
            question = question if harder else text
        self.last_question = question
        self.face.show("thinking")
        self.speak(self.brain.ask(question, harder), thinking=True)

    def _again(self, reply):
        """Say the last thing again, or do several things in a row."""
        if reply.do == "run":
            self.skills.running = True          # so a shortcut can't call itself
            try:
                for i, step in enumerate(reply.steps):
                    if (i and self.stop.is_set()) or not self.running.is_set():
                        break
                    Robot.hear(self, step)
            finally:
                self.skills.running = False
        elif not self.last_said:
            self.speak([Reply("I haven't said anything yet.", "confused", 0.4)])
        else:
            self.slower = 1.3 if reply.do == "slower" else 1.0
            try:
                self.speak([Reply(r.say, r.emotion, r.intensity, pause=r.pause) for r in self.last_said])
            finally:
                self.slower = 1.0

    def with_you(self):
        """Is this a good moment for a small nudge?"""
        return not self.quiet() and self.state != MIC_OFF
    def without_brain(self, text):
        """A chance to answer without Claude, for when it can't be reached. Gives a Reply, NOTHING or None."""
        return None

    def _do(self, what):
        if what == "sleep":
            self.go_to_sleep()
        elif what == "mic_off":
            self.mic_off()
        elif what == "names" and self.wake:
            self.wake.learn(self.memory.names)
        elif what == "wiped":
            self.brain.history, self.last_question = [], ""
        elif what == "shutdown":
            self.shutdown = True
            self.running.clear()

    # --- every moment -----------------------------------------------------------
    def tick(self):
        """Timers, buttons and falling asleep. Call this often."""
        while not self.presses.empty():
            key = self.presses.get()
            if key == "m" and self.state != MIC_OFF:
                self.mic_off()
            elif self.state != AWAKE:
                self.wake_up()
        if self.face.ringing():
            self._alarm()
        if self.background and self.background[1] and self.clock() > self.background[1]:
            self._pause()
            self.background = None
        nudges = self.skills.nudges_due(self.with_you())
        if (done := self.skills.due()) or nudges:
            was = self.state
            if done:
                self.speak(done, loud=True)
            if nudges:
                self.speak(nudges)
            if was == ASLEEP:
                self.face.sleep()
            elif was == MIC_OFF:
                self.face.show("mic_off")
        if self.state == AWAKE and self.clock() - self.last_seen > config.SLEEP_AFTER:
            self.go_to_sleep()

    def _alarm(self):
        """The face's alarm clock. Rings until the button is pressed."""
        self._pause()
        self.stop.clear()
        while self.face.ringing() and self.running.is_set() and not self.stop.is_set():
            if not self.effect("alarm"):            # the sound files aren't installed
                self.speaker.play(*beeps(), max(60, self.memory["volume"]), self.stop)
            self._stop_by_voice()
        if self.face.ringing():
            self.face.stop_alarm()
        self._resume()

    def _stop_by_voice(self, wait=2.5):
        """Between two rings, listen for "stop" or "snooze". Not with the microphone off."""
        if not (self.mic and self.listener and self.words) or self.state == MIC_OFF or self.stop.is_set():
            return
        self._fresh()
        until, latest = time.monotonic() + wait, time.monotonic() + 6
        while time.monotonic() < min(until, latest) and self.face.ringing() and self.running.is_set() and not self.stop.is_set():
            block = self.mic.read()
            if block is None:
                continue
            clip = self.listener.heard(block)
            if self.listener.talking:
                until = time.monotonic() + 1
            if clip is not None:
                said = self.words.read(clip).lower()
                print(f"You: {said}", flush=True)
                if re.search(r"\b(snooze|more minutes|later)\b", said):
                    self.face.snooze()
                    self.stop.set()
                elif re.search(r"\b(stop|off|okay|ok|awake|i'm up|enough|quiet|shut up|cancel|thanks|thank you)\b", said):
                    self.stop.set()
                if self.stop.is_set():
                    return
                until = time.monotonic() + 1.5      # that wasn't it, so give them another go

    def listen(self):
        """The main loop with a microphone."""
        self._ready_to_be_interrupted()
        self.effect("boot")
        self.mic.open()
        self.face.sleep()
        while self.running.is_set():
            self.tick()
            if self.state == MIC_OFF:
                time.sleep(0.05)
                continue
            block, self.cut_in = (self.cut_in, None) if self.cut_in is not None else (self.mic.read(), None)
            if block is None:
                continue
            if self.state == ASLEEP:
                if self.wake.heard(block):
                    self.wake_up()
                continue
            clip = self.listener.heard(block)
            if self.listener.talking:
                self.last_seen = self.clock()
            if clip is None:
                continue
            self.asked_at = began = self.clock()
            text = self.words.read(clip)
            cut, self.was_cut = self.was_cut, False
            if cut and self._own_words(text):
                text = ""
            self.took = {"words": self.clock() - began}
            if text:
                print(f"You: {text}", flush=True)
                self.hear(text)
                if "answer" in self.took:
                    print(f"   heard in {self.took['words']:.1f}s, spoke after {self.took['answer'] + config.END_OF_SPEECH:.1f}s")
            self.asked_at = None
        self._pause()
        self.mic.close()
        self.stop.clear()
        self.effect("shutdown")


def beeps(rate=24000):
    """Two seconds of a plain alarm: four beeps, then a rest."""
    t = np.arange(2 * rate) / rate
    return (0.5 * np.sin(2 * np.pi * 880 * t) * ((t < 1) & (t % 0.25 < 0.14))).astype(np.float32), rate


def power_off():
    if config.on_pi():
        subprocess.run(["sudo", "systemctl", "poweroff"], check=False)
    else:
        print("(On the Pi, this is where it would switch off. This computer is left alone.)")
