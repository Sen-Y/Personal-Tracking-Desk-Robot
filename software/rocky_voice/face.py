"""The link to Rocky's face. The voice only ever calls these few things."""
import threading


class NoFace:
    """Stand-in that prints what the face would show."""
    def __init__(self, quiet=False):
        self.quiet, self.shown = quiet, []

    def show(self, name, seconds=None, **data):
        self.shown.append(name)
        if not self.quiet:
            print(f"   ({name})")

    def sleep(self):
        self.show("sleeping")

    def wake(self):
        self.show("neutral")

    def rest(self):
        self.show("neutral")

    def voice(self, loudness):
        pass

    def ringing(self):
        return False

    def stop_alarm(self):
        pass

    def snooze(self):
        pass


class RealFace:
    """The animated face from robot_face, which this never changes."""
    def __init__(self):
        from robot_face import RobotFace
        from robot_face.settings import Settings
        self.face = RobotFace(settings=Settings.load())
        self.lock = threading.RLock()       # the face is drawn on one thread and changed on another

    def _do(self, what, *args, **data):
        with self.lock:
            return getattr(self.face, what)(*args, **data)

    def show(self, name, **data):
        self._do("show", name, **data)

    def sleep(self):
        self._do("sleep")

    def wake(self):
        self._do("wake")

    def rest(self):
        self._do("rest")

    def snooze(self):
        self._do("snooze")

    def stop_alarm(self):
        self._do("stop_alarm")

    def voice(self, loudness):
        with self.lock:
            self.face.voice = loudness

    def ringing(self):
        return bool(self.face.ringing)

    def window(self, running, pressed):
        """Show it in a window until `running` is cleared. Has to be on the main thread."""
        import pygame
        pygame.init()
        window, ticker = pygame.display.set_mode((960, 510)), pygame.time.Clock()
        pygame.display.set_caption("Rocky   (space: wake or interrupt, M: microphone)")
        while running.is_set():
            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    running.clear()
                elif e.type == pygame.KEYDOWN and e.key in (pygame.K_SPACE, pygame.K_m):
                    pressed("" if e.key == pygame.K_SPACE else "m")
            picture = self._do("render")
            window.blit(pygame.transform.scale(pygame.image.frombytes(picture.tobytes(), picture.size, "RGB"), (960, 510)), (0, 0))
            pygame.display.flip()
            ticker.tick(30)
        pygame.quit()
