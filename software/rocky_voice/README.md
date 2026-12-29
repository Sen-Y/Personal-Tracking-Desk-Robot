# Rocky's voice

Hears its name, listens, thinks, and talks back with sound effects. Runs on an ordinary computer now and a Raspberry Pi later.

## Set up

Needs Python 3.10 or newer. On Linux or a Pi, first run `sudo apt install libportaudio2`.

```
cd software
pip install -r requirements.txt -r rocky_voice/requirements.txt
python -m rocky_voice.download      # free offline models, about 370 MB
python -m rocky_voice --check       # what's ready and what's missing
```

## Run

```
python -m rocky_voice --text        # type instead of talking
python -m rocky_voice               # microphone and speaker
python -m rocky_voice --face        # with the animated face
python -m rocky_voice --say "Hello" # just try the voice
```

Say "wake up Rocky" or "hey Rocky". Enter wakes or interrupts it, `m` then Enter switches the microphone, `q` then Enter quits. It can't be interrupted by voice, because it ignores the microphone while it talks so it never answers itself.

## The control on its head

One spot on top of the head: a touch sensor (the plan) or a push button. **Tap** to wake, interrupt or stop the alarm. **Hold for a second** to switch the microphone off or on. A tap never switches the microphone back on. Wiring is at the top of `button.py`, and the choice is `HEAD` in `config.py`.

## What needs the internet

| Works offline | Needs internet |
|---|---|
| Wake phrase, sound effects, robot effect, timers, clock, volume, dice, coin, games, names, memory. The [whole Rocky](../README.md#without-internet) does much more | Answers to open questions (Claude) |
| Backup listening (Moonshine) and backup voice (Piper) | Better listening (Groq) and Fenrir's voice (Google) |

Without a key or a connection it uses the backup by itself.

## Keys and private things

Keys go in `~/.config/rocky/keys.env`, never in this folder:

```
ANTHROPIC_API_KEY=
GROQ_API_KEY=
GOOGLE_TTS_KEY=
```

Names, memories, usage counts and sounds are in the same private place. Ask "what do you know about me?", or say "forget about ..." or "forget everything".

## Things to say

- "Set a pasta timer for ten minutes", "how long is left", "cancel the timer"
- With the whole Rocky (`python -m rocky --voice`):
  - "Wake me up at 7:30", "set an alarm for six on weekdays", "when is my alarm?", and "stop" or "snooze" between two rings
  - "Remind me to call Sam at four", "what are my reminders?", "add milk, eggs and bread to my shopping list", "tick off the milk"
  - "Start a stopwatch", "focus for 25 minutes", "what's 15 percent of 80?", "how many cups in a liter?", "what time is it in Tokyo?", "how many days until Christmas?"
  - "Make it brighter", "show me the big clock", "look left", "show me a happy face", "can you see me?", "what can you do?"
- "Play a drumroll", "make a cat noise", "play rain for twenty minutes", "stop the rain", "what sounds can you make?"
- "Your new nickname is Sparky", "change your name to Pebbles", "my name is ..."
- "Remember that ...", "think harder about that"
- "Sound more robotic", "sound less robotic", "use your normal voice"
- "Be quiet for an hour" (still listens and shows faces; alarms and timers still sound), "you can talk again"
- "Go to sleep", "mic off", "shut down" (only switches off a real Pi)

## Sound effects

All 190 are listed in `sound_list.py`. The audio isn't in this public project. Put the files in `~/.config/rocky/sounds`, or make them again with an ElevenLabs key (about 4,000 credits, and it asks first):

```
python -m rocky_voice.make_sounds
python -m rocky_voice.make_sounds coin --again
```

Settings such as the voice, robot strength and time until sleep are in `config.py`. Tests: `python -m pytest`.
