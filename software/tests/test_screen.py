import sys
import types

import numpy as np
import pytest
from PIL import Image

from rocky_track.screen import PiScreen


class Panel:
    def __init__(self): self.sent, self.light = [], []
    def display(self, picture): self.sent.append(picture)
    def set_backlight(self, on): self.light.append(on)


def test_sends_only_changes_and_switches_the_light():
    panel, a, b = Panel(), Image.new("RGB", (320, 170)), Image.new("RGB", (320, 170), "red")
    screen = PiScreen(panel=panel)
    for picture, light in ((a, 1), (a, 1), (b, .2), (b, 0)):
        screen.show(picture, light)
    assert len(panel.sent) == 2 and panel.light == [True, False]


def test_upside_down():
    panel, picture = Panel(), Image.new("RGB", (320, 170))
    picture.putpixel((0, 0), (255, 0, 0))
    PiScreen(True, panel).show(picture)
    assert panel.sent[0].getpixel((319, 169)) == (255, 0, 0)


def test_the_real_package_gets_the_right_window(monkeypatch):
    """Runs the actual st7789 package with stand-ins for the Pi's pins, if it is installed."""
    wire, pins = [], {}

    class Spi:
        def __init__(self, port, cs): pass
        def xfer(self, data): wire.append((pins[25], bytes(data)))
    Lines = types.SimpleNamespace
    line = Lines(Direction=Lines(OUTPUT=1), Value=Lines(ACTIVE=1, INACTIVE=0))
    monkeypatch.setitem(sys.modules, "spidev", Lines(SpiDev=Spi))
    monkeypatch.setitem(sys.modules, "gpiod", Lines(LineSettings=lambda **k: None, line=line))
    monkeypatch.setitem(sys.modules, "gpiod.line", line)
    monkeypatch.setitem(sys.modules, "gpiodevice", Lines(get_pin=lambda pin, name, s: (Lines(set_value=pins.__setitem__), pin)))
    st7789 = pytest.importorskip("st7789")
    monkeypatch.setattr(st7789.time, "sleep", lambda s: None)
    screen = PiScreen()
    wire.clear()
    screen.show(Image.fromarray(np.full((170, 320, 3), (255, 0, 0), np.uint8)))
    head, pixels = wire[:11], b"".join(d for _, d in wire[11:])
    assert head == [(False, b"\x2a"), *((True, bytes([v])) for v in (0, 0, 1, 63)), (False, b"\x2b"), *((True, bytes([v])) for v in (0, 35, 0, 204)), (False, b"\x2c")]
    assert pixels == b"\xf8\x00" * 320 * 170
    monkeypatch.delitem(sys.modules, "st7789")
