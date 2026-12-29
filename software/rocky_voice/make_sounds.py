"""Make the sound effects with ElevenLabs. Costs about 11 credits a second, once.

    python -m rocky_voice.make_sounds --list             see them all and the cost
    python -m rocky_voice.make_sounds                    make every missing one (asks first)
    python -m rocky_voice.make_sounds coin chirp --again make these again
"""
import argparse
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import requests
from scipy.signal import butter, sosfiltfilt

from . import config
from .ears import wav
from .sound_list import SOUNDS
from .sounds import FOLDER

RATE, CREDITS = 24000, 11


def tidy(x, loops):
    """Cut silence from the ends and make them all about as loud as each other."""
    x = sosfiltfilt(butter(2, 150, "high", fs=RATE, output="sos"), x)     # a small speaker can't play deep bass
    peak = np.abs(x).max()
    if peak < 0.005:
        raise ValueError("silent")
    if not loops:
        loud = np.flatnonzero(np.abs(x) > peak * 0.008)
        x = x[max(0, loud[0] - RATE // 100):loud[-1] + RATE // 20].copy()
        fade = min(len(x) // 4, RATE // 40)
        x[-fade:] *= np.linspace(1, 0, fade)
    frames = x[:len(x) // 1200 * 1200].reshape(-1, 1200) if len(x) >= 1200 else x[None]
    loudness = np.sqrt((frames ** 2).mean(1)).max()     # the loudest 50 ms
    return x * min(0.2 / loudness, 0.9 / np.abs(x).max())


def make(name):
    group, seconds, loops, prompt = SOUNDS[name]
    r = requests.post("https://api.elevenlabs.io/v1/sound-generation", params={"output_format": f"pcm_{RATE}"},
                      headers={"xi-api-key": config.key("ELEVENLABS_API_KEY")}, timeout=90,
                      json={"text": prompt, "duration_seconds": seconds, "loop": loops, "prompt_influence": 0.5,
                            "model_id": "eleven_text_to_sound_v3"})
    if not r.ok:
        raise ValueError(f"{r.status_code} {r.text[:200]}")
    x = np.frombuffer(r.content[:len(r.content) // 2 * 2], "<i2").astype(np.float32) / 32768
    if len(x) > seconds * RATE * 1.6:                   # both ears: mix down to one
        x = x[:len(x) // 2 * 2].reshape(-1, 2).mean(1)
    FOLDER.mkdir(parents=True, exist_ok=True)
    (FOLDER / f"{name}.wav").write_bytes(wav(tidy(x, loops), RATE))
    return int(r.headers.get("character-cost", 0))


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("names", nargs="*")
    options.add_argument("--list", action="store_true")
    options.add_argument("--again", action="store_true")
    options.add_argument("--yes", action="store_true", help="don't ask before spending credits")
    options = options.parse_args()
    config.load_keys()
    if wrong := [n for n in options.names if n not in SOUNDS]:
        raise SystemExit("No such sound: " + ", ".join(wrong))
    todo = [n for n in options.names or SOUNDS if options.again or not (FOLDER / f"{n}.wav").exists()]
    cost = sum(SOUNDS[n][1] for n in todo) * CREDITS
    if options.list:
        for n, (group, seconds, *_ ) in SOUNDS.items():
            print(f"{group:17} {n:20} {seconds:4}s  {'made' if n not in todo else ''}")
    print(f"{len(todo)} of {len(SOUNDS)} to make, about {cost:.0f} credits.")
    if options.list or not todo:
        return
    if not config.key("ELEVENLABS_API_KEY"):
        raise SystemExit("Add ELEVENLABS_API_KEY to " + str(config.HOME / "keys.env"))
    if not options.yes and input("Spend that? (yes/no) ").strip().lower() not in ("y", "yes"):
        return
    spent = 0

    def one(name):
        try:
            return name, make(name), ""
        except (requests.RequestException, ValueError) as e:
            return name, 0, str(e)
    with ThreadPoolExecutor(3) as pool:
        for name, used, problem in pool.map(one, todo):
            spent += used
            print(f"  {name}: {problem or 'ok'}", flush=True)
    print("Credits used:", spent or "not reported")


if __name__ == "__main__":
    main()
