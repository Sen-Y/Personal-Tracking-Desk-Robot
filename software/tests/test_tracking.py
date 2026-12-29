import http.client
import json
import threading

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from rocky_track.cameras import PretendRoom
from rocky_track.head import Head
from rocky_track.monitor import Monitor
from rocky_track.servos import PiServos, PretendServos, pulse
from rocky_track.tracker import Tracker
from rocky_track.tuning import Tuning
from rocky_track.vision import Face, FaceFinder, choose, direction, position
from robot_face import RobotFace

BLANK = np.zeros((360, 640, 3), np.uint8)


class RecordingServos(PretendServos):
    real = True

    def __init__(self):
        super().__init__(moves_camera=True)
        self.sent, self.released = [], 0

    def write(self, pan, tilt):
        self.sent.append((pan, tilt))

    def release(self):
        self.released += 1


class World:
    """A person at a known angle, a camera on the head that lags, and a clock we control."""

    def __init__(self, servos=None, lag=0.12):
        self.now, self.person, self.others, self.lag = 100.0, (0, 0), [], lag
        self.tuning = Tuning(camera_delay=lag)
        self.head = Head(servos or PretendServos(moves_camera=True), self.tuning)
        self.face = RobotFace(lambda: self.now, lively=False)
        self.tracker = Tracker(self, self, self.head, self.face, self.tuning, lambda: self.now)
        self.name, self.pans = "test", []

    def find(self, picture):
        faces, pose = [], self.head.camera_at(self.now - self.lag)
        for who, size in [(self.person, 0.12)] + self.others:
            if who:
                x, y = position((who[0] - pose[0], who[1] - pose[1]), self.tuning.camera_view, (360, 640))
                if 0 < x < 1 and 0 < y < 1:
                    faces.append(Face(x - size / 2, y - size * 0.42, size, size, 0.9))
        return faces

    def run(self, seconds):
        for i in range(round(seconds * 50)):
            self.now += 0.02
            if i % 3 == 0:
                self.tracker.see(BLANK, self.now - self.lag)
            self.tracker.step(self.now)
            self.face.render()
            self.pans.append(self.head.pan)


@pytest.mark.parametrize("servos", [None, RecordingServos()])
@pytest.mark.parametrize("person", [(25, 0), (-25, 8), (55, -10)])
def test_head_turns_to_the_person_without_wobble(person, servos):
    w = World(servos)
    w.head.power(True)
    w.person = (person[0] / 2, person[1])
    w.run(1)
    w.person = person
    w.run(4)
    assert abs(w.head.pan - person[0]) < 1.5 and abs(w.head.tilt - person[1]) < 1.5
    assert max(abs(p) for p in w.pans) < abs(person[0]) + 1.5       # no overshoot, even with a late camera
    settled = w.pans[-50:]
    assert max(settled) - min(settled) < 0.2


def test_eyes_move_first_then_come_back_to_the_middle():
    w = World()
    w.run(0.5)
    for angle in range(0, 26, 2):               # a quick step to the side
        w.person = (angle, 0)
        w.run(0.02)
    w.run(0.2)
    assert w.face._target[0] < -0.4 and w.head.pan < 15             # camera's right is the screen's left
    w.run(4)
    assert abs(w.face._target[0]) < 0.1


def test_eyes_look_up_when_the_person_is_higher():
    w = World()
    w.person = (0, 14)
    w.run(0.3)
    assert w.face._target[1] < -0.2


def test_finds_you_again_after_a_fast_move():
    w = World()
    w.run(1)
    w.person = None
    w.run(0.6)
    w.person = (24, 0)
    w.run(0.3)
    assert w.tracker.where[0] > 20


def test_small_moves_only_move_the_eyes():
    w = World()
    w.person = (4, 0)
    w.run(2)
    assert w.head.pan == 0 and w.face._target[0] < -0.1


def test_never_past_the_limits_or_too_fast():
    w = World(RecordingServos())
    w.head.power(True)
    w.tuning.change(pan_limit=40, speed=50)
    for angle in (25, 50, 75, -20, -60):
        w.person = (angle, 40)
        w.run(3)
    sent = np.array(w.head.servos.sent)
    assert abs(sent[:, 0]).max() <= 40 and abs(sent[:, 1]).max() <= 15
    assert abs(np.diff(sent[:, 0])).max() <= 50 * 0.02 + 1e-6


def test_waits_then_goes_back_to_the_middle_when_nobody_is_there():
    w = World()
    w.person = (30, 0)
    w.run(3)
    w.person = None
    w.run(3)
    assert w.head.pan > 28 and w.tracker.state == "Lost you, waiting"
    w.run(5)
    assert abs(w.head.pan) < 0.5 and w.tracker.state == "Looking for someone"


def test_stays_with_the_same_person():
    w = World()
    w.person = (-10, 0)
    w.run(1)
    w.others = [((18, 0), 0.3)]                 # someone bigger walks in
    w.run(3)
    assert w.head.pan < 0
    w.person = None                             # a hand over the face for a second isn't leaving
    w.run(1)
    assert w.head.pan < 0
    w.run(4)
    assert w.head.pan > 10


def test_uncertain_faces_are_not_followed():
    w = World()
    w.tuning.change(certainty=0.95)
    w.person = (30, 0)
    w.run(2)
    assert w.head.pan == 0


def test_a_webcam_on_the_desk_does_not_run_away():
    w = World(PretendServos(moves_camera=False))
    w.person = (20, 0)
    w.run(5)
    assert abs(w.head.pan - 20) < 1.5


def test_real_motors_stay_off_until_switched_on_and_stop_means_stop():
    servos = RecordingServos()
    w = World(servos)
    w.person = (20, 0)
    w.run(2)
    assert not servos.sent and w.head.pan == 0 and w.face._target[0] < 0
    w.tracker.motors(True)
    w.run(2)
    assert servos.sent[0][0] < 2 and abs(w.head.pan - 20) < 1.5
    w.tracker.halt()
    sent = len(servos.sent)
    w.run(2)
    assert len(servos.sent) == sent and servos.released


def test_sleeping_is_still_and_silent():
    servos = RecordingServos()
    w = World(servos)
    w.head.power(True)
    w.run(1)
    w.face.sleep()
    w.person = (30, 0)
    w.run(0.1)
    sent, released = len(servos.sent), servos.released
    w.run(3)
    assert len(servos.sent) == sent and servos.released == released
    w.face.wake()
    w.run(3)
    assert abs(w.head.pan - 30) < 1.5


def test_sliders_only_work_when_not_following():
    w = World()
    w.person = None
    w.tracker.drive(30, 5)
    w.run(2)
    assert w.head.pan == 0
    w.tracker.follow(False)
    w.tracker.drive(30, 5)
    w.run(3)
    assert abs(w.head.pan - 30) < 0.5 and abs(w.head.tilt - 5) < 0.5


def test_reversed_and_trimmed_motors():
    servos = RecordingServos()
    w = World(servos)
    w.tuning.change(pan_backwards=True, pan_middle=5)
    w.head.power(True)
    w.person = (20, 0)
    w.run(3)
    assert abs(servos.sent[-1][0] + 25) < 1.5


def test_pulses_stay_in_a_safe_range(tmp_path):
    assert (pulse(0), pulse(30), pulse(-500), pulse(500)) == (1500, 1800, 700, 2300)
    for c in (0, 1):
        (tmp_path / f"pwm{c}").mkdir()
    s = PiServos(tmp_path)
    read = lambda c, n: int((tmp_path / f"pwm{c}" / n).read_text())
    s.write(30, -10)
    assert (read(0, "period"), read(0, "duty_cycle"), read(0, "enable")) == (20_000_000, 1_800_000, 1)
    assert read(1, "duty_cycle") == 1_400_000
    s.release()
    assert read(0, "enable") == read(1, "enable") == 0
    with pytest.raises(RuntimeError, match="dtoverlay"):
        PiServos(tmp_path / "missing")


def test_angles_and_pictures_agree():
    for a in ((0, 0), (31, 0), (-20, 12)):
        assert direction(position(a, 62, (360, 640)), 62, (360, 640)) == pytest.approx(a)
    assert position((31, 0), 62, (360, 640))[0] == pytest.approx(1)
    assert choose([], None) is None


def test_the_face_finder_loads_and_finds_nothing_in_an_empty_picture():
    assert [f for f in FaceFinder().find(BLANK) if f.sure > 0.5] == []


def test_a_broken_camera_is_reported_and_the_program_goes_on():
    tuning = Tuning()
    room = PretendRoom(lambda: tuning.camera_view)
    good, fail = room.read, threading.Event()

    def read():
        if fail.is_set():
            raise RuntimeError("unplugged")
        return good()
    room.read = read
    t = Tracker(room, room, Head(PretendServos(True), tuning), RobotFace(), tuning)
    t.start()
    try:
        assert t.view("camera") and t.view("face")
        fail.set()
        for _ in range(40):
            if t.report()["state"] == "No picture from the camera":
                break
            threading.Event().wait(0.05)
        assert t.report()["problem"] == "unplugged"
        fail.clear()
        n = t.view("camera", 0)[0]
        assert t.view("camera", n)
        threading.Event().wait(0.1)
        assert t.report()["problem"] is None
    finally:
        t.close()


@pytest.fixture
def page(tmp_path, monkeypatch):
    monkeypatch.setattr("rocky_track.tuning.FILE", tmp_path / "t.json")
    w = World()
    server = Monitor(w.tracker, port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def ask(method, path, body=None, key=server.key):
        c = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        c.request(method, f"{path}?key={key}", body if body is None or isinstance(body, bytes) else json.dumps(body))
        r = c.getresponse()
        return r.status, r.read()
    yield w, ask, tmp_path
    server.shutdown()
    server.server_close()


def test_page_needs_the_key(page):
    w, ask, _ = page
    for method, path in (("GET", "/"), ("GET", "/camera"), ("GET", "/state"), ("POST", "/do")):
        assert ask(method, path, {"do": "stop"} if method == "POST" else None, key="wrong")[0] == 403
    assert w.tracker.following
    assert ask("GET", "/")[0] == 200 and json.loads(ask("GET", "/state")[1])["state"]


def test_page_controls(page):
    w, ask, folder = page
    assert ask("POST", "/do", {"do": "tune", "value": {"speed": 60}})[0] == 200
    assert w.tuning.speed == 60 and Tuning.load(folder / "t.json").speed == 60
    ask("POST", "/do", {"do": "motors", "value": True})
    assert w.head.powered
    ask("POST", "/do", {"do": "stop"})
    assert not w.head.powered and not w.tracker.following
    for bad in ({"do": "tune", "value": {"speed": 9999}}, {"do": "tune", "value": {"close": 1}}, {"do": "close"}, {"do": "drive", "value": ["a", 1]},
                {"do": "drive", "value": [float("nan"), 0]}, {"do": "motors", "value": "yes"}, [], b"junk"):
        assert ask("POST", "/do", bad)[0] == 400, bad
    assert w.tuning.speed == 60
