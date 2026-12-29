"""Draw every animation into picture files for the preview page:  python tools/export_preview.py

Each clip goes from the neutral face into the animation, loops, then returns to neutral.
"""
import base64
import json
import sys
from datetime import datetime
from multiprocessing import Pool
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
from robot_face import RobotFace, demo  # noqa: E402
from robot_face.dots import H, W  # noqa: E402
from robot_face.screens import CARDS, SCREENS  # noqa: E402

FPS, INTRO, OUTRO, COLS = 25, 20, 12, 12
OUT = ROOT / "preview" / "clips"


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def film():
    clock = Clock()
    face = RobotFace(clock, lively=False)
    face._blink_at = -9
    return clock, face


def save(frames, name, cols=COLS):
    sheet = Image.new("RGB", (cols * W, -(-len(frames) // cols) * H))
    for i, frame in enumerate(frames):
        sheet.paste(frame, (i % cols * W, i // cols * H))
    sheet.save(OUT / f"{name}.webp", lossless=True, method=0)


def clip(job):
    name, level = job
    clock, face = film()
    data = {"level": level} if level else {}
    if name in demo.CLOCK:
        data.update(now=datetime(2026, 1, 1, 22, 38), alarm="07:00")
        if name == "alarm":
            data["now"] = datetime(2026, 1, 1, 7, 0)
    seconds = SCREENS[name].loop if name in SCREENS else 3.0
    loop = round(seconds * FPS)
    clock.now = 1.0
    face.render()
    face.show(name, **data)
    face._blink_at = clock.now + INTRO / FPS + 1.5
    frames = []
    for i in range(INTRO + loop + OUTRO):
        if i == INTRO + loop:
            face.show("neutral")
        clock.now = 1.0 + (i + 1) / FPS
        face.voice = demo.pretend_voice(i / FPS)
        frames.append(face.render())
    file = f"{name}-{level}" if level and level != "normal" else name
    save(frames, file)
    return file, dict(file=file, intro=INTRO, loop=loop, outro=OUTRO), frames[INTRO + (loop * 3 // 4)]


def gaze(_):
    """Neutral eyes looking in 9 x 5 directions, open and half shut, then one closed frame."""
    frames = []
    for half in (False, True):
        for y in range(5):
            for x in range(9):
                clock, face = film()
                face.show("attentive")
                face._gaze = face._target = (x / 4 - 1, y / 2 - 1)
                clock.now = 1.0
                face._blink_at = 1.0 - 0.045 if half else -9
                frames.append(face.render())
    clock, face = film()
    clock.now, face._blink_at = 1.0, 0.89
    frames.append(face.render())
    save(frames, "gaze", 9)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [(n, "normal" if n in CARDS else None) for _, group in demo.SECTIONS for n in group]
    jobs += [(n, level) for n in CARDS for level in ("low", "urgent")]
    with Pool() as pool:
        look = pool.apply_async(gaze, (0,))
        done = {f: (info, still) for f, info, still in pool.imap_unordered(clip, jobs)}
        look.get()
    names = [n for _, group in demo.SECTIONS for n in group]
    save([done[n][1] for n in names], "stills", 8)
    index = [dict(title=t, items=[dict(name=n, title=demo.title(n), still=names.index(n), card=n in CARDS, sleep="sleep" in n, loop=done[n][0]["loop"]) for n in group])
             for t, group in demo.SECTIONS]
    page = (ROOT / "preview" / "page.html").read_text()
    (ROOT / "preview" / "index.html").write_text(page.replace("/*SECTIONS*/[]", json.dumps(index)))
    pictures = {f.stem: "data:image/webp;base64," + base64.b64encode(f.read_bytes()).decode() for f in sorted(OUT.iterdir())}
    (ROOT / "preview" / "clips.js").write_text("const CLIPS=" + json.dumps(pictures, indent=0) + ";\n")
    print(len(list(OUT.iterdir())), "files,", sum(f.stat().st_size for f in OUT.iterdir()) // 1024, "KB")
