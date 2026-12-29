"""Follow a person and show what Rocky sees:  python -m rocky_track"""
import argparse
import signal
import socket
import time
import webbrowser

from robot_face import RobotFace
from robot_face.settings import Settings

from .cameras import PretendRoom, open_camera
from .head import Head
from .monitor import Monitor
from .screen import PiScreen
from .servos import PiServos, PretendServos
from .tracker import Tracker
from .tuning import Tuning
from .vision import FaceFinder


def main(build=None, about=__doc__):
    """`build` turns the tracker into the whole Rocky. Without it, only the tracking runs."""
    options = argparse.ArgumentParser(description=about)
    options.add_argument("--pretend", action="store_true", help="a made-up room and person, with no camera or motors")
    options.add_argument("--camera", default="auto", help="auto, pi, or a webcam number such as 0")
    options.add_argument("--servos", action="store_true", help="use the real motors (they still start switched off)")
    options.add_argument("--screen", action="store_true", help="show the face on Rocky's own screen")
    options.add_argument("--upside-down", action="store_true", help="turn the picture on that screen around")
    options.add_argument("--share", action="store_true", help="let other devices on your network open the page with its link")
    options.add_argument("--port", type=int, default=8080)
    options.add_argument("--quiet", action="store_true", help="don't open the browser")
    if build:
        options.add_argument("--voice", action="store_true", help="talk with the microphone and speaker instead of typing")
    options = options.parse_args()
    if options.pretend and options.servos:
        raise SystemExit("Choose --pretend or --servos, not both.")

    tuning = Tuning.load()
    screen = None
    try:
        screen = PiScreen(options.upside_down) if options.screen else None
        servos = PiServos() if options.servos else PretendServos(moves_camera=options.pretend)
        if options.pretend:
            camera = finder = PretendRoom(lambda: tuning.camera_view)
        else:
            camera, finder = open_camera(options.camera), FaceFinder()
    except (RuntimeError, OSError, ValueError) as problem:
        if screen:
            screen.close()
        raise SystemExit(f"Couldn't start. {problem}")
    head = Head(servos, tuning)
    if options.pretend:
        camera.pose = lambda: head.camera_at(time.monotonic() - tuning.camera_delay)
    tracker = Tracker(camera, finder, head, RobotFace(settings=Settings.load()), tuning)
    tracker.screen = screen
    if not options.pretend:
        tracker.reopen = lambda: open_camera(options.camera)
    try:
        app = build(tracker, options) if build else None
    except RuntimeError as problem:
        tracker.close()
        raise SystemExit(f"Couldn't start. {problem}")
    try:
        monitor = Monitor(tracker, "0.0.0.0" if options.share else "127.0.0.1", options.port, app)
    except OSError:
        tracker.close()
        raise SystemExit(f"Something else is using port {options.port}. Try --port {options.port + 1}")
    signal.signal(signal.SIGTERM, signal.default_int_handler)       # being told to stop ends as tidily as Ctrl+C
    tracker.start()
    if app:
        app.ended = monitor.shutdown
        app.start()
    link = f"http://localhost:{options.port}/?key={monitor.key}"
    print(f"\nWatch what Rocky sees:  {link}")
    if options.share:
        print(f"From another device:    http://{socket.gethostname()}.local:{options.port}/?key={monitor.key}")
        print("Anyone on your network with that link can see the camera and move Rocky. It changes at every start.")
    print("Press Ctrl+C to stop.\n")
    if not options.quiet:
        webbrowser.open(link)
    try:
        monitor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if app:
            app.close()
        tracker.close()
        monitor.server_close()
    return app


if __name__ == "__main__":
    main()
