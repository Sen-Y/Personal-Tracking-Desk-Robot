"""All of Rocky at once:  python -m rocky --pretend"""
from rocky_track.__main__ import main

from .app import Rocky, voice_parts


def build(tracker, options):
    from rocky_helpers.__main__ import make
    from rocky_voice.config import load_keys
    load_keys()
    return Rocky(tracker, make(), voice=voice_parts(tracker) if options.voice else None)


if __name__ == "__main__":
    app = main(build, __doc__)
    if app and app.talker.shutdown:
        from rocky_voice.robot import power_off
        power_off()
