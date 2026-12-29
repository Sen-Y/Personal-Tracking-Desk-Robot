"""Talk over Rocky and it stops.

The microphone also hears Rocky's own speaker, so an echo canceller takes away what Rocky is playing.
Whatever speech is left over is you.
"""
import threading
from collections import deque

import numpy as np

from . import config

RATE, FRAME = 16000, 160                    # the echo canceller works on a hundredth of a second at a time


class Interrupter:
    def __init__(self, delay_ms=100):
        import sherpa_onnx
        from livekit import rtc
        self.rtc = rtc
        self.apm = rtc.AudioProcessingModule(echo_cancellation=True, noise_suppression=True, high_pass_filter=True)
        self.delay_ms = delay_ms
        settings = sherpa_onnx.VadModelConfig()
        settings.silero_vad.model = str(config.MODELS / "silero_vad.onnx")
        settings.silero_vad.threshold = config.INTERRUPT_SURE
        settings.silero_vad.min_speech_duration = 0.1
        settings.silero_vad.min_silence_duration = 0.2
        settings.sample_rate = RATE
        self.vad = sherpa_onnx.VoiceActivityDetector(settings, buffer_size_in_seconds=10)
        self.lock = threading.Lock()
        self.spare = {"played": np.zeros(0, np.float32), "heard": np.zeros(0, np.float32)}
        self.reset()

    def reset(self):
        """A new thing to say. The canceller keeps what it has learnt about the room."""
        self.vad.reset()
        self.kept = deque(maxlen=15)        # the last second and a half, so your first words aren't lost
        self.talking = 0.0

    def _frames(self, which, block):
        data = np.concatenate([self.spare[which], block])
        end = len(data) - len(data) % FRAME
        self.spare[which] = data[end:]
        for at in range(0, end, FRAME):
            samples = (np.clip(data[at:at + FRAME], -1, 1) * 32767).astype(np.int16)
            yield self.rtc.AudioFrame(bytearray(samples.tobytes()), RATE, 1, FRAME)

    def played(self, block):
        """What the speaker is playing right now, at 16 kHz."""
        with self.lock:
            for frame in self._frames("played", block):
                self.apm.process_reverse_stream(frame)

    def heard(self, block):
        """True once you have been talking long enough to mean it. `block` is from the microphone."""
        clean = []
        with self.lock:
            for frame in self._frames("heard", block):
                self.apm.set_stream_delay_ms(self.delay_ms)
                self.apm.process_stream(frame)
                clean.append(np.frombuffer(frame.data, np.int16).astype(np.float32) / 32767)
        if not clean:
            return False
        clean = np.concatenate(clean)
        self.kept.append(clean)
        self.vad.accept_waveform(clean)
        while not self.vad.empty():
            self.vad.pop()
        loud = float(np.sqrt((clean ** 2).mean())) > config.INTERRUPT_LOUD
        self.talking = self.talking + len(clean) / RATE if loud and self.vad.is_speech_detected() else 0.0
        return self.talking >= config.INTERRUPT_AFTER

    def audio(self):
        """What has been heard lately, without Rocky's voice in it."""
        return np.concatenate(self.kept) if self.kept else np.zeros(0, np.float32)
