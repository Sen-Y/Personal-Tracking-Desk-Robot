"""Try the face in a window:  python -m robot_face"""
import argparse
import time

import pygame

from . import RobotFace, demo
from .dots import H, W
from .screens import CARDS
from .settings import MODES, STYLES, Settings

HELP = ("arrows: change face   1 2 3: card level   space: blink   A: play all   R: rest",
        "C: change mode   V: clock style   Z: sleep or wake   - and +: brightness   T: try the alarm   S: snooze   shift+S: stop")


def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("name", nargs="?", help="what to show first, such as happy or timer")
    options.add_argument("--scale", type=int, default=3)
    options.add_argument("--seconds", type=float, help="close by itself, for testing")
    options = options.parse_args()

    names = [n for _, group in demo.SECTIONS for n in group]
    starts = [names.index(group[0]) for _, group in demo.SECTIONS]
    if options.name and options.name not in names:
        raise SystemExit("Unknown name. Choose from: " + ", ".join(names))
    at, level, playing = names.index(options.name or "neutral"), "normal", False
    face = RobotFace(settings=Settings.load())

    pygame.init()
    size = (W * options.scale, H * options.scale)
    window = pygame.display.set_mode((size[0], size[1] + 76))
    pygame.display.set_caption("Rocky's face")
    label, ticker = pygame.font.Font(None, 30), pygame.time.Clock()
    small = pygame.font.Font(None, 20)
    began = changed = time.monotonic()

    def go(to):
        nonlocal at, changed
        at, changed = to % len(names), time.monotonic()
        face.show(names[at], **({"level": level} if names[at] in CARDS else {}))

    if options.name:
        go(at)
    while options.seconds is None or time.monotonic() - began < options.seconds:
        for e in pygame.event.get():
            if e.type == pygame.QUIT or (e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE):
                return pygame.quit()
            if e.type == pygame.MOUSEMOTION:
                face.look_at(e.pos[0] / size[0] * 2 - 1, e.pos[1] / size[1] * 2 - 1)
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_RIGHT:
                    go(at + 1)
                elif e.key == pygame.K_LEFT:
                    go(at - 1)
                elif e.key == pygame.K_DOWN:
                    go(next((s for s in starts if s > at), 0))
                elif e.key == pygame.K_UP:
                    go(next((s for s in reversed(starts) if s < at), starts[-1]))
                elif e.key == pygame.K_SPACE:
                    face.blink()
                elif e.key == pygame.K_r:
                    face.rest()
                elif e.key == pygame.K_t:
                    face.ring()
                elif e.key == pygame.K_s:
                    face.stop_alarm() if e.mod & pygame.KMOD_SHIFT else face.snooze()
                elif e.key == pygame.K_z:
                    face.wake() if face.asleep else face.sleep()
                elif e.key in (pygame.K_c, pygame.K_v, pygame.K_MINUS, pygame.K_EQUALS, pygame.K_PLUS):
                    s = face.settings
                    if e.key == pygame.K_c:
                        s.change(mode=MODES[(MODES.index(s.mode) + 1) % len(MODES)])
                    elif e.key == pygame.K_v:
                        s.change(clock_style=STYLES[(STYLES.index(s.clock_style) + 1) % len(STYLES)])
                    else:
                        which = "sleep_brightness" if face.asleep else "brightness"
                        step = -1 if e.key == pygame.K_MINUS else 1
                        s.change(**{which: round(min(1, max(0, getattr(s, which) + step * (0.04 if face.asleep else 0.1))), 2)})
                    s.save()
                    if e.key in (pygame.K_c, pygame.K_v):
                        face.rest()
                elif e.key == pygame.K_a:
                    playing = not playing
                elif e.key in (pygame.K_1, pygame.K_2, pygame.K_3):
                    level = ("low", "normal", "urgent")[e.key - pygame.K_1]
                    go(at)
        now = time.monotonic()
        if playing and now - changed > 3.5:
            go(at + 1)
        face.voice = demo.pretend_voice(now)
        picture = face.render()
        frame = pygame.image.frombytes(picture.tobytes(), picture.size, "RGB")
        window.fill((16, 20, 28))
        window.blit(pygame.transform.scale(frame, size), (0, 0))
        window.blit(label.render(demo.title(face.name), True, (235, 229, 216)), (12, size[1] + 6))
        for i, line in enumerate(HELP):
            window.blit(small.render(line, True, (142, 151, 163)), (12, size[1] + 34 + i * 19))
        pygame.display.flip()
        ticker.tick(30)
    pygame.quit()


if __name__ == "__main__":
    main()
