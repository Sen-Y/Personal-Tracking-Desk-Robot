"""Talk to Rocky.

    python -m rocky_voice --text      type instead of talking, and read the answers
    python -m rocky_voice             microphone and speaker
    python -m rocky_voice --face      the same, with the animated face in a window
    python -m rocky_voice --check     see what's set up
    python -m rocky_voice --hear      test the microphone: hear yourself, and see what was understood

While it runs: Enter wakes or interrupts it, m then Enter switches the microphone, q then Enter quits.
"""
import argparse
import sys
import threading
import time
from datetime import datetime

from rocky_helpers.lists import Lists

from . import config, download
from .brain import Brain
from .button import connect
from .face import NoFace, RealFace
from .reply import Reply
from .robot import ASLEEP, AWAKE, Robot, power_off
from .skills import Skills
from .sounds import Sounds
from .store import Memory, Usage
from .voice import Silent, Speaker, Voice


def check():
    print("Private folder:", config.HOME)
    for name, use in (("ANTHROPIC_API_KEY", "answers"), ("GROQ_API_KEY", "better hearing"), ("GOOGLE_TTS_KEY", "Fenrir's voice")):
        print(f"  {name:18}", "set" if config.key(name) else f"not set, needed for {use}")
    for what in download.FILES:
        print(f"  {what + ' model':18}", "ready" if download.folder(what).exists() else "missing: python -m rocky_voice.download")
    from .sound_list import SOUNDS
    print("  sound effects     ", sum(Sounds().has(n) for n in SOUNDS), "of", len(SOUNDS))
    try:
        import sounddevice
        print("  microphone        ", sounddevice.query_devices(kind="input")["name"])
        print("  speaker           ", sounddevice.query_devices(kind="output")["name"])
    except Exception as e:
        print("  sound              not found:", e)


class NoSound:
    def make(self, text, keep=False):
        return None, 0


def hearing_test(mic, listener, words, speaker, names, tries=3, wait=12):
    """Plays back what the microphone picked up, and prints what was made of it. Nothing is saved."""
    from .ears import RATE
    for n in range(1, tries + 1):
        mic.open()
        listener.reset()
        print(f"\n{n} of {tries}: say a sentence now.", flush=True)
        clip, end = None, time.monotonic() + wait
        while clip is None and time.monotonic() < end:
            block = mic.read()
            if block is not None:
                clip = listener.heard(block)
        mic.close()                         # or it would hear the playback
        if clip is None:
            print("I didn't hear any talking. Check which microphone Windows is using, and its level.")
            continue
        loud = float(abs(clip).max())
        note = "very quiet: move closer or turn up the microphone" if loud < 0.05 else "distorted: turn the microphone down" if (abs(clip) > 0.99).mean() > 0.001 else "fine"
        print(f"Loudness: {round(loud * 100)} out of 100 ({note})")
        text = words.read(clip)
        print(f"I understood ({words.used}): {text or '(nothing)'}")
        print("Playing back what I heard...", flush=True)
        speaker.play(clip, RATE, 100, threading.Event())


def typed(robot):
    print("Type to Rocky. It's asleep, so start with: wake up " + robot.memory["name"])
    robot.face.sleep()
    while robot.running.is_set():
        try:
            text = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        robot.tick()
        if text == "q":
            break
        if robot.state != AWAKE:
            if text.lower().rstrip(".!") in [f"{s} {n}".lower() for n in robot.memory.names for s in ("hey", "wake up")]:
                robot.wake_up()
            else:
                print("   (still asleep)" if robot.state == ASLEEP else "   (the mic is off, press Enter)")
                if not text and robot.state != ASLEEP:
                    robot.wake_up()
        elif text:
            robot.hear(text)


def keys(robot):
    for line in sys.stdin:
        if line.strip() == "q":
            robot.stop.set()
            robot.running.clear()
            return
        if line.strip() in ("", "m"):
            robot.press(line.strip())


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--text", action="store_true")
    options.add_argument("--face", action="store_true")
    options.add_argument("--check", action="store_true")
    options.add_argument("--say", metavar="WORDS", help="just say something, to try the voice")
    options.add_argument("--hear", action="store_true", help="test the microphone")
    options = options.parse_args()
    config.load_keys()
    if options.check:
        return check()
    if options.hear:
        if missing := [w for w in download.FILES if not download.folder(w).exists()]:
            raise SystemExit(f"Missing models ({', '.join(missing)}). First run: python -m rocky_voice.download")
        from .ears import Listener, Mic, Words
        names = Memory(config.HOME / "memory.json").names
        return hearing_test(Mic(), Listener(), Words(lambda: names), Speaker(NoFace()), names)

    memory, usage = Memory(config.HOME / "memory.json"), Usage(config.HOME / "usage.json")
    face = RealFace() if options.face and not options.text else NoFace()
    effects = Sounds()
    skills = Skills(memory, wall=lambda: datetime.now().astimezone(), effects=effects)
    skills.lists, skills.tells = Lists(), True
    parts = memory, skills, Brain(memory, usage)
    if options.text:
        robot = Robot(*parts, NoSound(), Silent(face), face)
        typed(robot)
    else:
        if missing := [w for w in download.FILES if not download.folder(w).exists()]:
            raise SystemExit(f"Missing models ({', '.join(missing)}). First run: python -m rocky_voice.download")
        if options.say:
            voice = Voice(usage)
            Robot(*parts, voice, Speaker(face), face).speak([Reply(options.say, "happy")])
            return print("Voice used:", voice.last)
        from .ears import Listener, Mic, Wake, Words
        robot = Robot(*parts, Voice(usage), Speaker(face), face, Mic(), Wake(memory.names), Listener(), Words(lambda: memory.names), effects=effects)
        print(f"Asleep. Say \"wake up {memory['name']}\". Enter wakes or interrupts, m is the mic, q quits.")
        head = connect(robot)               # kept, or it stops working
        threading.Thread(target=keys, args=(robot,), daemon=True).start()
        try:
            if options.face:
                loop = threading.Thread(target=robot.listen)
                loop.start()
                face.window(robot.running, robot.press)
                robot.stop.set()
                loop.join()
            else:
                robot.listen()
        except KeyboardInterrupt:
            pass
        robot.running.clear()
    if robot.shutdown:
        power_off()


if __name__ == "__main__":
    main()
