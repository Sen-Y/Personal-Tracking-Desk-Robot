"""The dot-matrix canvas: a grid of small square dots with text drawn on top."""
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 320, 170      # screen size in pixels
PITCH = 3            # one dot every 3 px: a 2 px dot and a 1 px gap. 5 looks chunkier.
MARGIN = 12          # keep this much clear at every edge

# Colours from the style sheet. Dots store the position in this list.
COLOURS = {
    "off": (15, 23, 41),        # an unlit dot, a touch lighter than the background
    "white": (255, 255, 255),
    "orange": (226, 120, 79),
    "cream": (235, 229, 216),
    "blue": (127, 212, 227),
    "green": (111, 207, 151),
    "red": (235, 87, 87),
    "slate": (63, 82, 108),
    "grey": (142, 151, 163),
    "deep": (42, 84, 104),      # dim blue
    "night": (92, 88, 74),      # eyes in the dark
}
BACKGROUND = (11, 18, 32)
_INDEX = {name: i for i, name in enumerate(COLOURS)}
_PALETTE = np.array(list(COLOURS.values()), np.uint8)
_FONTS = Path(__file__).parent / "fonts"


@lru_cache(maxsize=None)
def font(size, bold=True):
    return ImageFont.truetype(_FONTS / f"RobotoCondensed-{'Bold' if bold else 'Regular'}.ttf", size)


@lru_cache(maxsize=512)
def fit(text, size, width, bold=True, smallest=16):
    """The largest size that fits the width. Text that never fits ends in an ellipsis."""
    while size > smallest and font(size, bold).getlength(text) > width:
        size -= 1
    if font(size, bold).getlength(text) > width:
        while text and font(size, bold).getlength(text + "…") > width:
            text = text[:-1]
        text = text.rstrip() + "…"
    return text, size


@lru_cache(maxsize=128)
def _letters(text, rows):
    size = next(n for n in range(rows, rows * 3) if font(n).getbbox("0")[3] - font(n).getbbox("0")[1] >= rows)
    x0, y0, x1, y1 = font(size).getbbox(text)
    tile = Image.new("L", (x1 - x0, y1 - y0))
    ImageDraw.Draw(tile).text((-x0, -y0), text, 255, font(size))
    return np.asarray(tile) > 110


class Canvas:
    """Paint dots with masks made from X and Y (the centre of every dot, in pixels)."""

    def __init__(self, pitch=PITCH):
        self.pitch = pitch
        cols, rows = W // pitch, H // pitch
        self.left, self.top = (W - cols * pitch + 1) // 2, (H - rows * pitch + 1) // 2
        half = (pitch - 1) / 2
        self.X, self.Y = np.meshgrid(self.left + np.arange(cols) * pitch + half,
                                     self.top + np.arange(rows) * pitch + half)
        self._col = np.clip((np.arange(W) - self.left) // pitch, 0, cols - 1)
        self._row = np.clip((np.arange(H) - self.top) // pitch, 0, rows - 1)
        def lit(n, start, count):
            i = np.arange(n) - start
            return (i >= 0) & (i < count * pitch) & (i % pitch < pitch - 1)
        self._gap = ~(lit(H, self.top, rows)[:, None] & lit(W, self.left, cols)[None, :])
        self.clear()

    def clear(self):
        self.cells = np.zeros(self.X.shape, np.uint8)
        self.shift = 0          # moves everything drawn sideways, for sliding cards
        self._overlay = []

    # --- dots ---------------------------------------------------------------
    def fill(self, mask, colour):
        self.cells[mask] = _INDEX[colour]

    def at(self, cx, cy):
        """Dot positions measured from a point."""
        return self.X - cx - self.shift, self.Y - cy

    def disc(self, cx, cy, r, colour, inner=0):
        x, y = self.at(cx, cy)
        d = np.hypot(x, y)
        self.fill((d <= r) & (d >= inner), colour)

    def box(self, x0, y0, x1, y1, colour):
        x, y = self.at(0, 0)
        self.fill((x >= x0) & (x < x1) & (y >= y0) & (y < y1), colour)

    def line(self, x0, y0, x1, y1, thick, colour):
        x, y = self.at(x0, y0)
        dx, dy = x1 - x0, y1 - y0
        along = np.clip((x * dx + y * dy) / max(dx * dx + dy * dy, 1e-6), 0, 1)
        self.fill(np.hypot(x - along * dx, y - along * dy) <= thick / 2, colour)

    def stamp(self, art, cx, cy, colours, zoom=1):
        """Draw a small picture made of characters, one character per dot, centred on a point.

        `colours` is one colour name, or a dict from character to colour name.
        """
        if isinstance(colours, str):
            colours = {"#": colours}
        rows = art.strip("\n").split("\n")
        wide = max(map(len, rows))
        c0 = round((cx + self.shift - self.left) / self.pitch - wide * zoom / 2)
        r0 = round((cy - self.top) / self.pitch - len(rows) * zoom / 2)
        for r, row in enumerate(rows):
            for c, ch in enumerate(row):
                if ch in colours:
                    y, x = r0 + r * zoom, c0 + c * zoom
                    self.cells[max(y, 0):max(y + zoom, 0), max(x, 0):max(x + zoom, 0)] = _INDEX[colours[ch]]

    # --- smooth things on top -------------------------------------------------
    def text(self, text, x, y, size, colour="white", anchor="mm", width=None, bold=True, smallest=16):
        if width:
            text, size = fit(text, size, width, bold, smallest)
        self._overlay.append(("text", text, x + self.shift, y, size, colour, anchor, bold))

    def frame(self, x0, y0, x1, y1, radius, outline=None, fill=None, thick=2):
        s = self.shift
        self._overlay.append(("frame", (x0 + s, y0, x1 + s, y1), radius, outline, fill, thick))

    def stroke(self, points, colour, thick=3):
        self._overlay.append(("stroke", [(x + self.shift, y) for x, y in points], colour, thick))

    def picture(self, image, x, y):
        self._overlay.append(("picture", image, round(x + self.shift), round(y)))

    def wrap(self, text, size, width):
        lines = [""]
        for word in text.split():
            longer = f"{lines[-1]} {word}".strip()
            if lines[-1] and font(size).getlength(longer) > width:
                lines.append(word)
            else:
                lines[-1] = longer
        return lines

    def digits(self, text, x, y, rows, colour, align="middle"):
        """Big letters or numbers made of dots, `rows` dots tall."""
        mask = _letters(text, rows)
        tall, wide = mask.shape
        px = (x + self.shift - self.left) / self.pitch
        c0 = round(px - {"left": 0, "middle": wide / 2, "right": wide}[align])
        r0 = round((y - self.top) / self.pitch - tall / 2)
        rr, cc = np.nonzero(mask)
        rr, cc = rr + r0, cc + c0
        ok = (rr >= 0) & (rr < self.cells.shape[0]) & (cc >= 0) & (cc < self.cells.shape[1])
        self.cells[rr[ok], cc[ok]] = _INDEX[colour]

    def image(self, brightness=1.0):
        """The finished 320 x 170 picture."""
        rgb = _PALETTE[self.cells][self._row][:, self._col]
        rgb[self._gap] = BACKGROUND
        picture = Image.fromarray(rgb)
        draw = ImageDraw.Draw(picture)
        colour = lambda c: COLOURS[c] if isinstance(c, str) else c
        for kind, *a in self._overlay:
            if kind == "text":
                text, x, y, size, c, anchor, bold = a
                draw.text((round(x), round(y)), text, colour(c), font(size, bold), anchor=anchor)
            elif kind == "stroke":
                draw.line(a[0], colour(a[1]), a[2])
            elif kind == "picture":
                picture.paste(a[0], (a[1], a[2]))
            else:
                box, radius, outline, fill, thick = a
                draw.rounded_rectangle([round(v) for v in box], radius, colour(fill), colour(outline), thick)
        if brightness < 1:
            picture = picture.point([round(v * brightness) for v in range(256)] * 3)
        return picture
