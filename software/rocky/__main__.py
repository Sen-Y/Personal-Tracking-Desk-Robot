"""All of Rocky at once:  python -m rocky --pretend"""
import os

from rocky_track.__main__ import main

from .app import Rocky


def build(tracker):
    from rocky_helpers.__main__ import make
    client = None
    if os.environ.get("ANTHROPIC_API_KEY"):
        import anthropic
        client = anthropic.Anthropic(timeout=30, max_retries=1)
    return Rocky(tracker, make(client), client)


if __name__ == "__main__":
    main(build, __doc__)
