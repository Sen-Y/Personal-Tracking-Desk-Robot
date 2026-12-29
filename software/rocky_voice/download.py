"""Get the free offline models (about 370 MB):  python -m rocky_voice.download"""
import shutil
import tarfile
import tempfile

import requests

from . import config

RELEASES = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
KWS = "sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01"
STT = "sherpa-onnx-moonshine-base-en-int8"
FILES = {"wake": ("kws-models/", KWS), "stt": ("asr-models/", STT),
         "piper": ("tts-models/", f"vits-piper-{config.PIPER_VOICE}")}


def folder(what):
    return config.MODELS / FILES[what][1]


def fetch(url, file):
    with requests.get(url, stream=True, timeout=30) as r:
        r.raise_for_status()
        shutil.copyfileobj(r.raw, file)


def main():
    config.MODELS.mkdir(parents=True, exist_ok=True)
    vad = config.MODELS / "silero_vad.onnx"
    if not vad.exists():
        with open(vad.with_suffix(".new"), "wb") as f:
            fetch(RELEASES + "asr-models/silero_vad.onnx", f)
        vad.with_suffix(".new").replace(vad)
    for what, (group, name) in FILES.items():
        if folder(what).exists():
            continue
        print("Downloading", name, "...", flush=True)
        with tempfile.TemporaryDirectory(dir=config.MODELS) as spare:
            with tempfile.TemporaryFile(dir=spare) as f:
                fetch(f"{RELEASES}{group}{name}.tar.bz2", f)
                f.seek(0)
                with tarfile.open(fileobj=f, mode="r:bz2") as t:
                    t.extractall(spare, filter="data")
            (config.MODELS / spare / name).rename(folder(what))
    print("All models are in", config.MODELS)


if __name__ == "__main__":
    main()
