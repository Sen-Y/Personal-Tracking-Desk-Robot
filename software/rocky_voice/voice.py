"""Talking: Google's voice when there's a key, otherwise Piper on this computer."""
import base64
import hashlib
import io
import re
import threading
import time
import wave

import numpy as np
import requests

from . import config, download
from .net import net


def samples(data):
    with wave.open(io.BytesIO(data)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768, w.getframerate()


def _piper():
    try:
        import piper_tts as piper
    except ImportError:
        import piper
    return piper


class Voice:
    """Turns text into sound."""
    def __init__(self, usage):
        self.usage, self.piper, self.lock, self.last = usage, None, threading.Lock(), ""
        self.pace = 1.0                 # 1.2 is slower, 0.9 is faster

    def make(self, text, keep=False):
        """(sound, rate). `keep` saves short fixed phrases, so they're free and instant next time."""
        text = re.sub(r"[*_#`<>\[\]]", "", text).strip()
        pace = f"|{self.pace:g}" if self.pace != 1 else ""
        if config.key("GOOGLE_TTS_KEY"):
            saved = config.HOME / "phrases" / (hashlib.sha256(f"{config.VOICE}|{text}{pace}".encode()).hexdigest()[:24] + ".wav")
            if saved.exists():
                self.last = "saved"
                return samples(saved.read_bytes())
            # Counted before asking, so the count can only be too high, never too low.
            if net.up("voice") and self.usage.take("google_letters", len(text.encode()), config.GOOGLE_LIMIT):
                try:
                    data = self._google(text)
                    if keep:
                        saved.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                        saved.write_bytes(data)
                    self.last = "google"
                    return samples(data)
                except (requests.RequestException, ValueError, KeyError, wave.Error, EOFError) as e:
                    net.failed("voice")
                    print("Google's voice didn't answer, using Piper:", type(e).__name__, getattr(getattr(e, "response", None), "status_code", ""))
            elif net.up("voice"):
                print("Close to Google's free amount for this month, using Piper.")
        self.last = "piper"
        return self._piper(text)

    def _google(self, text):
        r = requests.post(
            "https://texttospeech.googleapis.com/v1/text:synthesize", timeout=(3, 8),
            headers={"X-Goog-Api-Key": config.key("GOOGLE_TTS_KEY")},
            json={"input": {"text": text}, "voice": {"languageCode": config.VOICE[:5], "name": config.VOICE},
                  "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": 24000, "speakingRate": round(1 / self.pace, 2)}})
        r.raise_for_status()
        return base64.b64decode(r.json()["audioContent"])

    def _piper(self, text):
        with self.lock:
            if not self.piper:
                PiperVoice = _piper().PiperVoice
                self.piper = PiperVoice.load(str(download.folder("piper") / f"{config.PIPER_VOICE}.onnx"))
            parts = list(self.piper.synthesize(text, _piper().SynthesisConfig(length_scale=self.pace)))
        return np.concatenate([p.audio_float_array for p in parts]), parts[0].sample_rate


class Speaker:
    """Plays sound, and tells the face how loud each moment is."""
    def __init__(self, face):
        self.face = face
        self.tap = None                 # told what's being played, so the microphone can ignore it

    def play(self, sound, rate, volume, stop, mouth=True):
        """Returns False if it was interrupted."""
        import sounddevice
        sound, step = sound * (volume / 100) ** 1.5, rate // 20
        tap = self.tap
        if tap:
            from scipy.signal import resample_poly
            copy = resample_poly(sound, 16000, rate).astype(np.float32)
        with sounddevice.OutputStream(samplerate=rate, channels=1, dtype="float32") as out:
            for at in range(0, len(sound), step):
                if stop.is_set():
                    out.abort()
                    self.face.voice(0)
                    return False
                block = sound[at:at + step]
                if mouth:
                    self.face.voice(min(1.0, float(np.sqrt((block ** 2).mean())) * 5))
                if tap:
                    tap(copy[at * 16000 // rate:(at + step) * 16000 // rate])
                out.write(block.reshape(-1, 1).copy())
            time.sleep(out.latency)
        self.face.voice(0)
        return True


class Silent:
    """For --text mode: shows words instead of playing them."""
    def __init__(self, face):
        pass

    def play(self, *_, **__):
        return True
