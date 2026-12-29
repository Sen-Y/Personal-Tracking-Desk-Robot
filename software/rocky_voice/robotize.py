"""A light robot tint on Rocky's voice. Works on any voice, offline."""
import numpy as np
from scipy.signal import butter, lfilter, sosfilt


def robotize(x, rate, strength):
    """strength 0 is the natural voice, 0.4 a light tint, 1 a full tin robot."""
    if strength <= 0 or len(x) < rate // 20:
        return x
    # A very short echo of itself, like talking inside a small metal body.
    delay = int(rate * 0.0065)
    echo = np.zeros(delay + 1)
    echo[0], echo[-1] = 1, -0.62
    metal = lfilter([1.0], echo, x)
    # A fast steady flutter, which takes some of the breath and warmth out.
    flutter = x * np.sin(2 * np.pi * 55 * np.arange(len(x)) / rate) * 1.4
    y = (1 - 0.45 * strength) * x + 0.5 * strength * metal + 0.4 * strength * flutter
    # Like a small speaker: a little less deep and a little less airy.
    y = sosfilt(butter(1, [120 + 130 * strength, min(rate * 0.45, 9000 - 3500 * strength)], "band", fs=rate, output="sos"), y)
    same = np.sqrt((x ** 2).mean() / max((y ** 2).mean(), 1e-12))
    y = y * same
    return (y * min(1, 0.95 / max(np.abs(y).max(), 1e-9))).astype(np.float32)
