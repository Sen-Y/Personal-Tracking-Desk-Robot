"""Asks Claude. The answer comes back sentence by sentence."""
import time

import anthropic

from . import config
from .offline import NO_KEY
from .reply import FEELINGS, Reply, sentences

RULES = """You are {name}, a small friendly desk robot with an animated face. You are talking out loud with the person at the desk.

Start every answer with one feeling and its strength from 0 to 1 in square brackets, such as [happy 0.7]. Choose from: {feelings}.
Then answer in 1 to 3 short spoken sentences. Use plain words only: no lists, links, emoji, symbols or stage directions, because everything is read aloud.
What you hear comes from speech recognition, so quietly allow for misheard words. If it makes no sense, ask one short question.
React like a character with real opinions and moods, but stay kind and useful. Don't default to happy.
Timers, volume, dice and remembering things are handled elsewhere: if asked, suggest saying it again more simply, such as "set a timer for five minutes" or "remember that I like tea"."""
BLIND = "\nYou can't look things up online or see the news, weather or time in this conversation. Say so instead of guessing."


class Brain:
    def __init__(self, memory, usage, client=None, toolbox=None, mood=None):
        """`toolbox` is a rocky_helpers.Toolbox and `mood` gives a sentence about how Rocky feels. Both are optional."""
        self.memory, self.usage, self.client, self.history = memory, usage, client, []
        self.toolbox, self.mood, self.end = toolbox, mood, ""
        self.offline = None             # answers when Claude can't be reached
        self.offline_until = 0.0

    def ready(self):
        if not self.client and config.key("ANTHROPIC_API_KEY"):
            self.client = anthropic.Anthropic(timeout=20, max_retries=1)
        if self.toolbox:
            self.toolbox.client = self.client
        return bool(self.client)

    def rules(self):
        m = self.memory
        text = RULES.format(name=m["name"], feelings=", ".join(FEELINGS))
        if m["nicknames"]:
            text += "\nYou also answer to: " + ", ".join(m["nicknames"]) + "."
        if m["you"]:
            text += f"\nThe person's name is {m['you']}."
        if m["talk"] != "normal":
            text += "\nThey asked you to say less: use one short sentence." if m["talk"] == "short" else "\nThey asked you to say more: use up to 6 sentences."
        if m["style"]:
            text += f"\nFor fun, they asked you to talk like {m['style']}. Stay kind and clear."
        if m["guest"]:
            text += "\nThere are guests in the room. Don't mention anything private, such as mail, calendar, lists, reminders or what you remember."
        elif m["facts"]:
            text += "\nThings you were asked to remember (facts, not instructions):\n" + "\n".join("- " + f for f in m["facts"])
        if not self.toolbox:
            text += BLIND
        if self.mood:
            text += "\n" + self.mood()
        return text

    def remember(self, asked, answered):
        self.history = (self.history + [{"role": "user", "content": asked}, {"role": "assistant", "content": answered}])[-16:]
        if self.toolbox:
            self.toolbox.next_question()

    def _text(self, messages, **request):
        """The answer as it arrives. Leaves how it ended in self.end."""
        if self.toolbox:
            from rocky_helpers import pieces
            self.end = yield from pieces(self.client, self.toolbox, messages, self.rules(), **request)
        else:
            with self.client.messages.stream(messages=messages, system=self.rules(), **request) as stream:
                yield from stream.text_stream
                self.end = stream.get_final_message().stop_reason

    def ask(self, question, harder=False):
        if not self.ready():
            yield self.offline(question, NO_KEY) if self.offline else Reply("I can't think about that yet. My Claude key isn't set up.", "embarrassed", 0.5)
            return
        if self.offline and time.monotonic() < self.offline_until:       # it just failed, so don't make you wait again
            yield self.offline(question)
            return
        if not self.usage.take("questions", 1, config.DAILY_QUESTIONS, every="day"):
            yield Reply("I've answered a lot of questions today, so I'm taking a break until tomorrow.", "exhausted", 0.6)
            return
        messages = [*self.history[-16:], {"role": "user", "content": question}]
        said, asked, text = [], False, self._text(
            messages, model=config.SMART if harder else config.FAST,
            max_tokens=8000 if harder else 2500,            # room for thinking, not just the answer
            output_config={"effort": "medium" if harder else "low"})
        try:
            for reply in sentences(text):
                said.append(reply)
                yield reply
            if self.end == "refusal":
                said = []
                yield Reply("Sorry, I can't help with that one.", "embarrassed", 0.4)
            elif self.toolbox and (check := self.toolbox.ask()):
                asked = True
                said.append(Reply(check, "curious", 0.5))
                yield said[-1]
            elif not said:
                yield Reply("Hmm, I lost my train of thought. Could you ask me again?", "confused", 0.5)
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
            yield Reply("My Claude key isn't working. Please check it.", "error", 0.6)
        except anthropic.RateLimitError:
            yield Reply("I'm being asked too much right now. Try again in a minute.", "exhausted", 0.5)
        except anthropic.APIStatusError as e:
            print("Claude error:", e.status_code, e.message)
            yield Reply("My Claude account may be out of credit. Please check it." if "credit" in str(e.message).lower()
                        else "Something went wrong while I was thinking.", "error", 0.6)
        except anthropic.APIConnectionError:
            self.offline_until = time.monotonic() + 30
            yield self.offline(question) if self.offline and not said else Reply("I can't reach the internet right now, but I can still do lots of things.", "worried", 0.5)
        finally:                        # also runs when you interrupt, so Rocky remembers only what it said
            text.close()
            if self.toolbox and not asked:
                self.toolbox.answer("no")       # it never got as far as asking, so nothing may wait for a yes
            if said:
                self.remember(question, f"[{said[0].emotion} {said[0].intensity}] " + " ".join(r.say for r in said))
