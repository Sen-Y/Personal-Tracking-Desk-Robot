"""The page that shows what Rocky sees. Every request needs the secret key from the link."""
import hmac
import json
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

PAGE = Path(__file__).parent / "monitor.html"


class Monitor(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, tracker, host="127.0.0.1", port=8080, app=None):
        self.app = app                  # the whole Rocky, when it is running
        self.tracker, self.key = tracker, secrets.token_urlsafe(12)
        super().__init__((host, port), Handler)

    def do(self, order):
        """Carry out one thing the page asked for. Wrong values raise ValueError."""
        tracker, what, value = self.tracker, order.get("do"), order.get("value")
        if what in ("follow", "motors", "sleep", "watch"):
            if not isinstance(value, bool):
                raise ValueError(f"{what} is on or off")
            if what == "sleep":
                with tracker.lock:
                    tracker.face.sleep() if value else tracker.face.wake()
            else:
                getattr(tracker, what)(value)
        elif what == "stop":
            tracker.halt()
        elif what == "drive":
            if not (isinstance(value, list) and len(value) == 2 and all(type(v) in (int, float) and abs(v) <= 180 for v in value)):
                raise ValueError("drive needs two angles")
            tracker.drive(*value)
        elif what == "tune":
            if not isinstance(value, dict):
                raise ValueError("tune needs names and values")
            with tracker.lock:
                tracker.tuning.change(**value)
                tracker.tuning.save()
        elif self.app:
            self.app.do(what, value)
        else:
            raise ValueError("I don't know how to do that")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass                            # the key is in the address, so keep it out of any log

    def _allowed(self):
        given = parse_qs(urlsplit(self.path).query).get("key", [""])[0]
        if hmac.compare_digest(given.encode(), self.server.key.encode()):
            return True
        self._send(403, b"Open the full link that Rocky printed, including the key.", "text/plain")
        return False

    def _send(self, code, body, kind):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self._private()
        self.end_headers()
        self.wfile.write(body)

    def _private(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")

    def do_GET(self):
        if not self._allowed():
            return
        path = urlsplit(self.path).path
        if path == "/":
            self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        elif path == "/state":
            self._send(200, json.dumps({**self.server.tracker.report(), **(self.server.app.report() if self.server.app else {})}).encode(), "application/json")
        elif path == "/tuning":
            self._send(200, json.dumps(self.server.tracker.tuning.describe()).encode(), "application/json")
        elif path in ("/camera", "/face"):
            self._stream(path[1:])
        else:
            self._send(404, b"Nothing here", "text/plain")

    def do_POST(self):
        if not self._allowed():
            return
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size < 10_000:
                raise ValueError("That request is empty or too big")
            order = json.loads(self.rfile.read(size))
            if not isinstance(order, dict):
                raise ValueError("That isn't a request I understand")
            self.server.do(order)
            self._send(200, b"{}", "application/json")
        except (ValueError, OSError) as problem:
            self._send(400, str(problem).encode(), "text/plain; charset=utf-8")

    def _stream(self, name):
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=picture")
        self._private()
        self.end_headers()
        number = 0
        try:
            while self.server.tracker._running:
                new = self.server.tracker.view(name, number)
                if new:
                    number, data = new
                    self.wfile.write(b"--picture\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % len(data) + data + b"\r\n")
        except OSError:
            pass                        # the page was closed
