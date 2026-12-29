"""Finding faces in a picture, and choosing which one to follow. Nothing is saved or sent anywhere."""
from dataclasses import dataclass
from math import atan, degrees, radians, tan
from pathlib import Path

import cv2

MODEL = Path(__file__).parent / "model" / "face_detection_yunet_2023mar.onnx"


@dataclass
class Face:
    x: float                    # the box, in parts of the picture: 0 is left or top, 1 is right or bottom
    y: float
    w: float
    h: float
    sure: float

    @property
    def middle(self):
        return self.x + self.w / 2, self.y + self.h * 0.42       # about eye level


class FaceFinder:
    """YuNet, a very small face finder that runs on the Pi itself."""

    def __init__(self, width=320):
        self.width = width
        self.net = cv2.FaceDetectorYN.create(str(MODEL), "", (width, width), 0.3, 0.3, 50)

    def find(self, picture):
        high, wide = picture.shape[:2]
        size = (self.width, max(32, round(self.width * high / wide)))
        self.net.setInputSize(size)
        found = self.net.detect(cv2.resize(picture, size, interpolation=cv2.INTER_AREA))[1]
        return [] if found is None else [
            Face(r[0] / size[0], r[1] / size[1], r[2] / size[0], r[3] / size[1], float(r[14])) for r in found.tolist()]


def choose(faces, last, gone=0.0):
    """Stay with the same person if they're still there, otherwise pick whoever looks closest.

    `gone` is how many seconds ago they were last seen. Somebody who has only just gone (a turned head,
    a hand) isn't swapped for another person, and the longer it is, the further they may have moved.
    """
    if not faces:
        return None
    if last is not None:
        lx, ly = last.middle

        def away(f):
            return ((f.middle[0] - lx) ** 2 + (f.middle[1] - ly) ** 2) ** 0.5
        nearest = min(faces, key=away)
        alike = 0.6 < nearest.w / max(last.w, 1e-6) < 1.6
        if away(nearest) < max(0.18, last.w * 1.2) + (0.5 * gone if alike else 0):
            return nearest
        if gone < 1.5:
            return None
    return max(faces, key=lambda f: f.w * f.h)


def direction(point, view, shape):
    """The angle from the middle of the picture to a point in it: right and up are positive."""
    high, wide = shape
    reach = tan(radians(view / 2))
    return degrees(atan((point[0] * 2 - 1) * reach)), degrees(atan((1 - point[1] * 2) * reach * high / wide))


def position(angles, view, shape):
    """The reverse: where in the picture something at these angles appears."""
    high, wide = shape
    reach = tan(radians(view / 2))
    limit = [min(max(a, -80), 80) for a in angles]
    return (tan(radians(limit[0])) / reach + 1) / 2, (1 - tan(radians(limit[1])) / (reach * high / wide)) / 2
