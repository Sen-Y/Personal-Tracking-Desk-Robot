"""Set up and try Rocky's helpers.

    python -m rocky_helpers              see what's connected
    python -m rocky_helpers signin       connect Gmail and Google Calendar
    python -m rocky_helpers town Boston  for the weather
    python -m rocky_helpers updates      the list of things Rocky couldn't do, to copy
    python -m rocky_helpers chat         type to Claude with all the tools
"""
import os
import sys

from . import google, keep, weather
from .google import Google, NotReady
from .lists import Lists
from .talk import pieces
from .toolbox import Toolbox

PERSON = "You are Rocky, a small friendly desk robot talking out loud. Answer in 1 to 3 short spoken sentences, with no lists, links or symbols."


def make(client=None, model="claude-haiku-5-5"):
    """A toolbox with whatever has been set up."""
    return Toolbox(Google() if google.ready() else None, weather.Weather() if keep.read(weather.PLACE, {}) else None, Lists(), client, model)


def chat():
    import anthropic
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise NotReady("Set ANTHROPIC_API_KEY first.")
    client, history = anthropic.Anthropic(timeout=30), []
    box = make(client)
    print("Type to Rocky. Empty line to stop.")
    while question := input("> ").strip():
        if question.lower() == "new conversation":
            history.clear()
            box.new_conversation()
            continue
        if done := box.answer(question):
            print(done)
            continue
        said, talking = "", pieces(client, box, [*history[-16:], {"role": "user", "content": question}], PERSON,
                                   model=box.model, max_tokens=2000, output_config={"effort": "low"})
        for bit in talking:
            said += bit
            print(bit, end="", flush=True)
        ask = box.ask()
        print(f"\n{ask}" if ask else "")
        if said.strip():
            history += [{"role": "user", "content": question}, {"role": "assistant", "content": said.strip() + (f" {ask}" if ask else "")}]
        box.next_question()


def main():
    what, more = (sys.argv[1] if len(sys.argv) > 1 else ""), " ".join(sys.argv[2:])
    from rocky_voice.config import load_keys
    load_keys()
    try:
        if what == "signin":
            google.sign_in()
            print("Connected.")
        elif what == "town" and more:
            print("Weather for", weather.set_town(more))
        elif what == "updates":
            from .wishes import Wishes
            print(Wishes().page())
        elif what == "chat":
            chat()
        elif what:
            print(__doc__)
        else:
            print("Private folder:", keep.HOME)
            print("  Gmail and Calendar:", "signed in" if google.ready() else "not connected: python -m rocky_helpers signin")
            print("  Weather:", keep.read(weather.PLACE, {}).get("name", "no town yet: python -m rocky_helpers town NAME"))
            lists = Lists()
            print(f"  To-dos: {sum(not t['done'] for t in lists.todos)}, reminders: {len(lists.reminders)}")
            print("  Claude key:", "set" if os.environ.get("ANTHROPIC_API_KEY") else "not set in this window")
    except NotReady as problem:
        raise SystemExit(str(problem))


if __name__ == "__main__":
    main()
