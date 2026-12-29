"""Hearing: the wake phrase, when you've finished talking, and turning that into words."""
import io
import queue
import re
import threading
import wave

import numpy as np
import requests

from . import config, download
from .net import net

RATE = 16000
BLOCK = 1600                            # a tenth of a second


def wav(samples, rate):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    return out.getvalue()


class Mic:
    """The real microphone. While closed, nothing at all is recorded."""
    def __init__(self):
        self.blocks, self.stream = queue.Queue(maxsize=100), None

    def open(self):
        import sounddevice
        if self.stream:
            return
        self.clear()
        device = sounddevice.query_devices(kind="input")
        self.rate = RATE
        try:
            sounddevice.check_input_settings(channels=1, samplerate=RATE)
        except sounddevice.PortAudioError:      # many USB mics only do 44.1 or 48 kHz
            self.rate = int(device["default_samplerate"])
        self.stream = sounddevice.InputStream(samplerate=self.rate, channels=1, dtype="float32",
                                              blocksize=self.rate // 10, callback=self._heard)
        self.stream.start()

    def _heard(self, data, frames, when, status):
        try:
            self.blocks.put_nowait(data[:, 0].copy())
        except queue.Full:
            pass

    def close(self):
        if self.stream:
            self.stream.close()
            self.stream = None
        self.clear()

    def clear(self):
        while not self.blocks.empty():
            self.blocks.get_nowait()

    def read(self):
        """The next tenth of a second, or None if there isn't one."""
        try:
            block = self.blocks.get(timeout=0.2)
        except queue.Empty:
            return None
        if self.rate != RATE:
            from scipy.signal import resample_poly
            block = resample_poly(block, RATE, self.rate).astype(np.float32)
        return block


class Wake:
    """Listens for "wake up <name>" and "hey <name>". New names work straight away."""
    def __init__(self, names):
        import sentencepiece
        self.folder = download.folder("wake")
        self.pieces = sentencepiece.SentencePieceProcessor(model_file=str(self.folder / "bpe.model"))
        self.learn(names)

    def learn(self, names):
        import sherpa_onnx
        phrases = [f"{start} {n}".upper() for n in names for start in ("wake up", "hey")]
        lines = [" ".join(self.pieces.encode(p, out_type=str)) + f" :{config.WAKE_BOOST} #{config.WAKE_THRESHOLD} @{p.replace(' ', '_')}" for p in phrases]
        config.HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
        file = config.HOME / "wake_phrases.txt"
        file.write_text("\n".join(lines) + "\n", encoding="utf-8")     # Windows would otherwise refuse the ▁ marks
        part = "epoch-12-avg-2-chunk-16-left-64"
        self.spotter = sherpa_onnx.KeywordSpotter(
            tokens=str(self.folder / "tokens.txt"), encoder=str(self.folder / f"encoder-{part}.int8.onnx"),
            decoder=str(self.folder / f"decoder-{part}.onnx"), joiner=str(self.folder / f"joiner-{part}.int8.onnx"),
            num_threads=1, keywords_file=str(file))
        self.reset()

    def reset(self):
        self.stream = self.spotter.create_stream()

    def heard(self, block):
        """The phrase, if it was just said."""
        self.stream.accept_waveform(RATE, block)
        while self.spotter.is_ready(self.stream):
            self.spotter.decode_stream(self.stream)
            if found := self.spotter.get_result(self.stream):
                self.reset()
                return found
        return ""


class Listener:
    """Collects one whole thing you said, and leaves out the silence."""
    def __init__(self):
        import sherpa_onnx
        settings = sherpa_onnx.VadModelConfig()
        settings.silero_vad.model = str(config.MODELS / "silero_vad.onnx")
        settings.silero_vad.min_silence_duration = config.END_OF_SPEECH
        settings.silero_vad.min_speech_duration = 0.1       # longer misses "stop" and "rock"
        settings.silero_vad.max_speech_duration = 25
        settings.sample_rate = RATE
        self.vad = sherpa_onnx.VoiceActivityDetector(settings, buffer_size_in_seconds=40)
        self.recent, self.heard_so_far = np.zeros(0, np.float32), 0

    def reset(self):
        self.vad.reset()
        self.recent, self.heard_so_far = np.zeros(0, np.float32), 0
        while not self.vad.empty():
            self.vad.pop()

    @property
    def talking(self):
        return self.vad.is_speech_detected()

    def heard(self, block):
        """The recording once you've stopped talking, otherwise None."""
        self.vad.accept_waveform(block)
        self.recent = np.concatenate([self.recent, block])[-40 * RATE:]
        self.heard_so_far += len(block)
        if self.vad.empty():
            return None
        # The detector notices speech a little late, so take a bit from before it too.
        first = self.heard_so_far - len(self.recent)
        start, size = self.vad.front.start, len(self.vad.front.samples)
        clip = self.recent[max(0, start - first - int(0.4 * RATE)):start - first + size].copy()
        self.vad.pop()
        return clip


class Words:
    """Speech to text: Groq when there's a key and internet, otherwise on this computer."""
    def __init__(self, names):
        self.names, self.local, self.lock = names, None, threading.Lock()

    def read(self, clip):
        if config.key("GROQ_API_KEY") and net.up("groq"):
            try:
                text = self._groq(clip)
                self.used = "Groq"
                return text
            except (requests.RequestException, ValueError, KeyError) as e:
                net.failed("groq")
                print("Groq didn't answer, using the offline listener:", type(e).__name__)
        self.used = "offline listener"
        return self._offline(clip)

    def _groq(self, clip):
        r = requests.post(
            "https://api.groq.com/openai/v1/audio/transcriptions", timeout=(3, 8),
            headers={"Authorization": "Bearer " + config.key("GROQ_API_KEY")},
            files={"file": ("speech.wav", wav(clip, RATE), "audio/wav")},
            data={"model": config.STT, "language": "en", "response_format": "verbose_json", "temperature": "0",
                  "prompt": "Talking to a robot called " + ", ".join(self.names()) + "."})
        r.raise_for_status()
        heard = r.json()
        parts = heard.get("segments") or []
        if parts and all(p.get("no_speech_prob", 0) > 0.6 for p in parts):
            return ""                   # a cough or a door, not words
        return heard["text"].strip()

    def _offline(self, clip):
        import sherpa_onnx
        with self.lock:
            if not self.local:
                at = download.folder("stt")
                self.local = sherpa_onnx.OfflineRecognizer.from_moonshine(
                    preprocessor=str(at / "preprocess.onnx"), encoder=str(at / "encode.int8.onnx"),
                    uncached_decoder=str(at / "uncached_decode.int8.onnx"), cached_decoder=str(at / "cached_decode.int8.onnx"),
                    tokens=str(at / "tokens.txt"), num_threads=3)
            stream = self.local.create_stream()
            stream.accept_waveform(RATE, np.concatenate([np.zeros(3200, np.float32), clip, np.zeros(4800, np.float32)]))
            self.local.decode_stream(stream)
            return stream.result.text.strip()


def without_name(text, names):
    """ "Hey Rocky, what time is it?" becomes "what time is it?". """
    any_name = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
    return re.sub(rf"^\W*(?:(?:hey|hi|hello|ok|okay|wake up)\W+)?(?:{any_name})\b\W*", "", text, count=1, flags=re.I)
