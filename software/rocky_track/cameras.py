"""Where pictures come from: the Pi camera, a USB webcam, or a made-up room."""
import time
from math import sin

import cv2
import numpy as np

from .vision import Face, position

SIZE = (640, 360)


class PiCamera:
    name = "Pi camera"

    def __init__(self):
        from picamera2 import Picamera2
        self.camera = Picamera2()
        whole = self.camera.sensor_resolution       # use the full view, not a crop from the middle
        self.camera.configure(self.camera.create_video_configuration(
            main={"size": SIZE, "format": "RGB888"}, raw={"size": (whole[0] // 2, whole[1] // 2)},
            controls={"FrameRate": 30}, buffer_count=3))
        self.camera.start()

    def read(self):
        return self.camera.capture_array("main")    # picamera2's RGB888 is in the order OpenCV wants

    def close(self):
        self.camera.stop()
        self.camera.close()


class Webcam:
    def __init__(self, which=0):
        self.name = f"Webcam {which}"
        self.camera = cv2.VideoCapture(which)
        if not self.camera.isOpened():
            raise RuntimeError(f"Webcam {which} didn't open. Is it plugged in, not used by another app, and allowed "
                               "in the computer's privacy settings?")
        self.camera.set(cv2.CAP_PROP_FRAME_WIDTH, SIZE[0])
        self.camera.set(cv2.CAP_PROP_FRAME_HEIGHT, SIZE[1])
        self.camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    def read(self):
        good, picture = self.camera.read()
        if not good:
            raise RuntimeError(f"{self.name} stopped sending pictures")
        return picture

    def close(self):
        self.camera.release()


def open_camera(which="auto"):
    if which in ("auto", "pi"):
        try:
            return PiCamera()
        except Exception as problem:                # not a Pi, not installed, or no camera attached
            if which == "pi":
                raise RuntimeError(f"The Pi camera didn't open: {problem}") from problem
    return Webcam(0 if which == "auto" else int(which))


class PretendRoom:
    """A drawn room with somebody walking around in it. The picture turns when the pretend head does."""
    name = "Pretend room"

    def __init__(self, view, clock=time.monotonic):
        self.view, self.clock, self.started = view, clock, clock()
        self.pose = lambda: (0.0, 0.0)              # the tracker replaces this
        self.faces = []

    def person(self, t):
        """Where the person is, in degrees. They leave the room for a while each minute."""
        t %= 60
        if 40 < t < 50:
            return None
        return 42 * sin(t * 0.42) + 8 * sin(t * 1.1), 5 * sin(t * 0.6) + 2

    def read(self):
        time.sleep(1 / 30)
        return self.draw(self.person(self.clock() - self.started), self.pose())

    def draw(self, person, pose):
        wide, high = SIZE
        view, shape = self.view(), (high, wide)
        picture = np.full((high, wide, 3), (92, 78, 66), np.uint8)

        def spot(pan, tilt):
            x, y = position((pan - pose[0], tilt - pose[1]), view, shape)
            return int(x * wide), int(y * high)
        floor = spot(pose[0], -16)[1]
        cv2.rectangle(picture, (0, floor), (wide, high), (58, 74, 98), -1)
        for angle in range(-120, 121, 15):
            if abs(angle - pose[0]) < 70:
                x = spot(angle, 0)[0]
                cv2.line(picture, (x, 0), (x, floor), (110, 96, 82), 2)
                cv2.putText(picture, str(angle), (x + 6, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (150, 136, 122), 1, cv2.LINE_AA)
        self.faces = []
        if person and abs(person[0] - pose[0]) < view / 2 + 12:
            x, y = spot(*person)
            r = 34
            cv2.ellipse(picture, (x, y + 150), (78, 100), 0, 0, 360, (120, 90, 200), -1, cv2.LINE_AA)
            cv2.ellipse(picture, (x, y), (r, 44), 0, 0, 360, (150, 190, 232), -1, cv2.LINE_AA)
            cv2.ellipse(picture, (x, y - 14), (r + 2, 34), 0, 180, 360, (40, 52, 74), -1, cv2.LINE_AA)
            for side in (-13, 13):
                cv2.circle(picture, (x + side, y), 4, (40, 40, 40), -1, cv2.LINE_AA)
            cv2.ellipse(picture, (x, y + 16), (12, 8), 0, 20, 160, (60, 60, 140), 2, cv2.LINE_AA)
            if 0 < x < wide:
                self.faces = [Face((x - r) / wide, (y - 37) / high, 2 * r / wide, 88 / high, 0.99)]
        return picture

    def find(self, picture):
        """Stands in for the face finder, which isn't fooled by drawings."""
        return self.faces

    def close(self):
        pass
