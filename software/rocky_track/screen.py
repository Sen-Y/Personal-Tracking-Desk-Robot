"""Rocky's own small screen: 1.9 inch, 320 x 170, with an ST7789 chip.

    signal   GPIO   Pi pin
    DIN      10     19
    CLK      11     23
    CS       8      24
    DC       25     22
    RST      27     13
    BL       23     16      many guides use GPIO 18, but the speaker amp needs that one
"""
DC, RST, BACKLIGHT = 25, 27, 23
SPEED = 40_000_000                      # lower this if the picture has specks or tears
OFFSET = 35                             # the chip has room for 240 rows and this screen uses the middle 170


class PiScreen:
    def __init__(self, upside_down=False, panel=None):
        self.upside_down = upside_down
        self._last = self._lit = None
        if panel is None:
            try:
                from st7789 import ST7789
            except ImportError:
                raise RuntimeError("The screen needs one more package. Run: pip install st7789") from None
            try:
                panel = ST7789(port=0, cs=0, dc=DC, rst=RST, backlight=BACKLIGHT, width=320, height=170, rotation=0,
                               offset_top=OFFSET, spi_speed_hz=SPEED)
            except (OSError, SystemExit) as problem:        # the package exits when a pin is taken
                raise RuntimeError(f"The screen isn't answering. Is SPI switched on in raspi-config? ({problem})") from None
        self.panel = panel

    def show(self, picture, brightness=1.0):
        """Send a picture if it changed. At zero brightness the light behind it goes off too."""
        raw = picture.tobytes()
        if raw != self._last:
            self._last = raw
            self.panel.display(picture.rotate(180) if self.upside_down else picture)
        lit = brightness > 0
        if lit != self._lit:
            self._lit = lit
            self.panel.set_backlight(lit)

    def close(self):
        self.panel.set_backlight(False)
        self._lit = False
