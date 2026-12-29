"""Turns spoken numbers, sums, units and times into real ones. All offline."""
import ast
import math
import operator
import re
from datetime import date, datetime, timedelta

ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
SMALL = {**{w: i for i, w in enumerate(ONES)}, **{w: (i + 2) * 10 for i, w in enumerate(TENS)}}
BIG = {"hundred": 100, "thousand": 10 ** 3, "million": 10 ** 6, "billion": 10 ** 9}
_NINE = "(?:" + "|".join(ONES[1:10]) + ")"
_TO99 = "(?:(?:" + "|".join(TENS) + f")(?:[ -]{_NINE})?|" + "|".join(sorted(ONES, key=len, reverse=True)) + ")"
_TO999 = f"(?:(?:{_TO99}|an?) hundred(?: (?:and )?{_TO99})?|{_TO99})"
SPOKEN = re.compile(rf"\b(?:(?:{_TO999}|an?) (?:thousand|million|billion)(?: (?:and )?{_TO999}(?: thousand)?)*|{_TO999})(?: point(?: (?:{'|'.join(ONES[:10])}))+)?\b")

def _value(words):
    whole, _, after = words.partition(" point")
    total = part = 0
    for w in re.split(r"[ -]", whole):
        if w in SMALL:
            part += SMALL[w]
        elif w == "hundred":
            part = (part or 1) * 100
        elif w in BIG:
            total, part = total + (part or 1) * BIG[w], 0
    digits = "".join(str(SMALL[w]) for w in after.split())
    return f"{total + part}.{digits}" if digits else str(total + part)


# Other ways to say the same thing, turned into the way the skills know.
_THING = r"((?!time|space|help|money|people|to )\w+(?: \w+){0,2})"
OTHER_WAYS = [(re.compile(a, re.I), b) for a, b in (
    (r"^(?:don't let me forget|don't forget|i need to remember|help me remember|i have to remember|i mustn't forget|i can't forget) to (?=.)", "remind me to "),
    (r"^(?:set|make|create|add) (?:a |me a )?reminder (?:for|at) (?=\d|noon|midnight|half|quarter|(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b)", "remind me at "),
    (r"^(?:set|make|create|add) (?:a |me a )?reminder (?:for |on )?", "remind me "),
    (r"^(?:i|we) need to (?:buy|get|pick up) (?:some |more )?" + _THING + "$", r"add \1 to my shopping list"),
    (r"^we(?:'re| are) (?:almost |all )?out of " + _THING + "$", r"add \1 to my shopping list"),
    (r"^we need (?:some|more) " + _THING + "$", r"add \1 to my shopping list"),
    (r"\bgrocer(?:y|ies) list\b", "shopping list"),
    (r"^(?:do you know|have you got|got|do you have) any (joke|riddle|fun fact|fact)s$", r"tell me a \1"),
    (r"^(?:put on|start playing|turn on) (?:some |the )?(.+?) (?:sounds?|noises?)$", r"play \1 sounds"),
    (r"^(?:stop playing|stop that|turn (?:it|that) off|enough)$", "stop"),
    (r"^(?:night[ -]night|nighty[ -]night|sweet dreams|sleep well)$", "good night"),
    (r"^(?:turn|make) (?:the |your )?(?:screen |brightness )(up|brighter)$", "brighten the screen"),
    (r"^(?:turn|make) (?:the |your )?(?:screen |brightness )(down|dimmer|darker)$", "dim the screen"),
    (r"^how (?:tall|long|heavy|far|hot|cold|much) is ((?:\d|an? )\S*(?: \S+){1,3} in \S+)$", r"what's \1"),
    (r"^(?:cancel|forget (?:about )?it)$", "never mind"),
    (r"^mute$", "mute yourself"),
    (r"^(?:shut up|hush|zip it|silence)$", "quiet"),
)]


def reworded(text):
    text = text.strip().rstrip(".!?")
    text = re.sub(r"^(?:(?:please|okay|ok|hey|um|uh|well|so|can you|could you|will you|would you),? )+", "", text.replace("\u2019", "'"), flags=re.I)
    for way, plain in OTHER_WAYS:
        text = way.sub(plain, text)
    return text


def digits(text):
    """ "twenty five point five" becomes "25.5"."""
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    text = re.sub(r"\b(\d+(?:\.\d+)?) (thousand|million|billion)\b", lambda f: say(float(f[1]) * BIG[f[2]]).replace(",", ""), text)
    return SPOKEN.sub(lambda f: _value(f[0]), text)


def say(x):
    """A number as you'd say it."""
    if isinstance(x, float) and x.is_integer() and abs(x) < 1e15:
        x = int(x)
    if isinstance(x, int):
        return f"{x:,}"
    small = abs(x) < 1
    return f"{x:.3g}" if small and abs(x) >= 0.0001 else f"{x:,.2f}".rstrip("0").rstrip(".")


# --- sums ---------------------------------------------------------------------------
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow}


def _work_out(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_work_out(node.operand)
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        a, b = _work_out(node.left), _work_out(node.right)
        if isinstance(node.op, ast.Pow) and (abs(b) > 64 or abs(a) > 1e6):
            raise OverflowError
        return OPS[type(node.op)](a, b)
    raise ValueError


def maths(text):
    """The answer to "15 percent of 80", None if it isn't a sum. Can raise ZeroDivisionError or OverflowError."""
    text = digits(text)
    if re.fullmatch(r"\d+ ?[/-] ?\d+", text):       # 9/11 and 24/7 are names, not sums
        return None
    n = r"(\d+(?:\.\d+)?)"
    if off := re.fullmatch(rf"{n} ?(?:%|percent) off(?: of)? \$?{n}(?: dollars)?", text):
        return float(off[2]) * (1 - float(off[1]) / 100)
    if root := re.fullmatch(rf"(?:the )?(square|cube) root of {n}", text):
        return round(math.pow(float(root[2]), 1 / 2 if root[1] == "square" else 1 / 3), 10)
    for words, sign in ((r"\bhalf of\b", "0.5*"), (r"\b(a )?third of\b", "1/3*"), (r"\b(a )?quarter of\b", "0.25*"), (r"\btwice\b|\bdouble\b", "2*"), (r"(?: ?%| percent) of\b", "/100*"), (r"\bplus\b|\band\b", "+"), (r"\bminus\b|\btake away\b", "-"),
                        (r"\b(multiplied by|times|x)\b|×", "*"), (r"\b(divided by|over)\b|÷", "/"), (r"\bto the power of\b|\^", "**"),
                        (r"\bsquared\b", "**2"), (r"\bcubed\b", "**3"), (r"\bnegative\b", "-")):
        text = re.sub(words, sign, text)
    if not re.fullmatch(r"[\d\s.+*/()-]+", text) or not re.search(r"\d\s*(\*\*|[+*/-])\s*[\d(-]", text) or len(text) > 80:
        return None
    try:
        answer = _work_out(ast.parse(text.strip(), mode="eval").body)
    except (SyntaxError, ValueError):
        return None
    if abs(answer) > 1e15:
        raise OverflowError
    return round(answer, 10)


# --- units ----------------------------------------------------------------------------
UNITS = {}
for kind, lines in {
    "length": "0.001 mm millimeter millimetre, 0.01 cm centimeter centimetre, 1 m meter metre, 1000 km kilometer kilometre, 0.0254 inch inches, 0.3048 ft foot feet, 0.9144 yd yard, 1609.344 mi mile",
    "weight": "0.001 mg milligram, 1 g gram, 1000 kg kilo kilogram, 28.349523 oz ounce, 453.59237 lb lbs pound, 6350.29318 stone, 1000000 tonne",
    "volume": "1 ml milliliter millilitre, 1000 l liter litre, 4.928922 tsp teaspoon, 14.786765 tbsp tablespoon, 29.573530 fluid_ounce, 236.588237 cup, 473.176473 pint, 946.352946 quart, 3785.411784 gallon",
    "time": "1 second, 60 minute, 3600 hour, 86400 day, 604800 week, 31557600 year", "speed": "1 kph km/h, 1.609344 mph, 3.6 m/s",
    "data": "1 mb megabyte, 1000 gb gigabyte, 1000000 tb terabyte, 0.001 kb kilobyte"}.items():
    for entry in lines.split(", "):
        size, *names = entry.split()
        for name in names:
            for n in (name, name + "s", name + "es"):
                UNITS.setdefault(n.replace("_", " "), (kind, float(size), names[-1].replace("_", " ")))
for spoken, short in {"kilometers per hour": "kph", "kilometres per hour": "kph", "miles per hour": "mph", "meters per second": "m/s"}.items():
    UNITS[spoken] = UNITS[short]
HEAT = {"f": "f", "fahrenheit": "f", "c": "c", "celsius": "c", "centigrade": "c", "kelvin": "k"}
UNIT = "(" + "|".join(re.escape(u) for u in sorted([*UNITS, *HEAT], key=len, reverse=True)) + ")"


def convert(text):
    """ "5 miles to km" gives (5.0, "miles", 8.05, "km"), or None."""
    text = digits(text).replace("°", " ").replace("degrees ", "")
    text = re.sub(r"\bhalf an? ", "0.5 ", text)
    text = re.sub(r"\s+", " ", text)
    n = r"(-?\d+(?:\.\d+)?|an?)"
    if found := re.fullmatch(rf"(?:convert |what's |what is |how much is )?{n} ?{UNIT} (?:to|in|into|as) {UNIT}", text):
        amount, a, b = found.groups()
    elif found := re.fullmatch(rf"how many {UNIT}(?: are)?(?: there)? (?:in|is) {n} ?{UNIT}", text):
        b, amount, a = found.groups()
    else:
        return None
    x = 1.0 if amount in ("a", "an") else float(amount)
    if a in HEAT and b in HEAT:
        c = {"f": (x - 32) / 1.8, "c": x, "k": x - 273.15}[HEAT[a]]
        return x, a, round({"f": c * 1.8 + 32, "c": c, "k": c + 273.15}[HEAT[b]], 1), b
    if a in HEAT or b in HEAT:
        return None
    if UNITS[a][0] != UNITS[b][0]:                  # an ounce can also be a drink
        if {a.rstrip("s"), b.rstrip("s")} & {"ounce", "oz"}:
            a, b = ("fluid ounces" if u.rstrip("s") in ("ounce", "oz") else u for u in (a, b))
        if UNITS[a][0] != UNITS[b][0]:
            return None
    return x, a, x * UNITS[a][1] / UNITS[b][1], b


# --- lengths of time, and lists ---------------------------------------------------------
WORDS = {**SMALL, "hundred": 100, "a": 1, "an": 1, "couple": 2}
CLOCKS = {"second": 1, "minute": 60, "hour": 3600}
NUMBER = r"(?:\d+|" + "|".join([*TENS, *reversed(ONES), "hundred"]) + r")(?:[ -](?:" + "|".join(ONES[1:10]) + r"))?"
SKIP = set("my the a an that i is are am of to about what me you your do have for in on and".split())


def number(text):
    return sum(int(w) if w.isdigit() else WORDS.get(w, 0) for w in re.split(r"[ -]", text))


def length(text):
    """Seconds in "an hour and ten minutes", or 0."""
    text = re.sub(r"\bhalf an? hour\b", "30 minutes", text)
    text = re.sub(r"\b(an?|one) hour and a half\b", "90 minutes", text)
    text = re.sub(rf"\b({NUMBER}|an?) and a half (minute|hour)s?\b",
                  lambda f: f"{int((number(f[1]) + 0.5) * CLOCKS[f[2]])} seconds", text)
    text = re.sub(rf"\b({NUMBER}|an?) (minute|hour)s? and a half\b",
                  lambda f: f"{int((number(f[1]) + 0.5) * CLOCKS[f[2]])} seconds", text)
    return sum(number(n) * CLOCKS[u] for n, u in re.findall(rf"\b({NUMBER}|an?|couple)(?: of)?[ -](second|minute|hour)s?\b", text))


def spoken(seconds):
    seconds, parts = max(1, round(seconds)), []
    for unit, size in (("hour", 3600), ("minute", 60), ("second", 1)):
        n, seconds = divmod(seconds, size)
        if n:
            parts.append(f"{n} {unit}{'s' * (n != 1)}")
    return " and ".join(parts[:2])


def words(text):
    return {w.rstrip("s") for w in re.findall(r"[a-z0-9]+", text.lower().replace("'s", ""))} - {w.rstrip("s") for w in SKIP}


def listed(items):
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


# --- dates and times ----------------------------------------------------------------------
MONTHS = "january february march april may june july august september october november december".split()
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
ORDER = {w: i + 1 for i, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth".split())}
ORDER |= {"thirtieth": 30, **{f"{t}{j}{w}": n + i for t, n in (("twenty", 20), ("thirty", 30)) for w, i in list(ORDER.items())[:9] for j in " -" if n + i <= 31}}
NTH = "(" + "|".join(sorted(ORDER, key=len, reverse=True)) + r"|\d{1,2}(?:st|nd|rd|th)?)"
MONTH = "(" + "|".join(MONTHS) + ")"


def easter(year):
    a, b, c = year % 19, year // 100, year % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    i = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * i) // 451
    return date(year, (h + i - 7 * m + 114) // 31, (h + i - 7 * m + 114) % 31 + 1)


def _thanksgiving(year):
    first = date(year, 11, 1)
    return first + timedelta((3 - first.weekday()) % 7 + 21)


SPECIAL = {"christmas eve": (12, 24), "christmas": (12, 25), "halloween": (10, 31), "new year's eve": (12, 31), "new years eve": (12, 31), "new year's": (1, 1), "new years": (1, 1), "new year": (1, 1),
           "valentine's": (2, 14), "valentines": (2, 14), "st patrick's": (3, 17), "saint patrick's": (3, 17), "independence": (7, 4), "spring": (3, 20), "summer": (6, 21), "fall": (9, 22), "autumn": (9, 22), "winter": (12, 21), "easter": easter, "thanksgiving": _thanksgiving}


def _next(today, make):
    for year in range(today.year, today.year + 9):      # 29 February can be years away
        try:
            if (day := make(year)) >= today:
                return day
        except ValueError:
            pass


def day_and_year(text, today):
    """ "june twenty first, nineteen ninety five" as a date, or None."""
    parts = text.replace(",", "").split()
    for i in range(2, len(parts)):
        year = digits(" ".join(parts[i:])).replace(" ", "")
        if re.fullmatch(r"(19|20)\d\d", year) and (day := the_date(" ".join(parts[:i]) + " " + year, today)):
            return day


def the_date(text, today):
    """The next date someone means by "march third", "friday" or "christmas", or None."""
    text = re.sub(r"^(?:on |the )+", "", text.strip())
    if found := re.fullmatch(rf"{MONTH} (?:the )?{NTH}(?:,? (\d{{4}}))?", text):
        month, day, year = found.groups()
    elif found := re.fullmatch(rf"{NTH}(?: of)? {MONTH}(?:,? (\d{{4}}))?", text):
        day, month, year = found.groups()
    else:
        name = re.sub(r" day$", "", text)
        if name in SPECIAL:
            s = SPECIAL[name]
            return _next(today, s if callable(s) else lambda y: date(y, *s))
        if text in ("today", "tonight"):
            return today
        if text == "tomorrow":
            return today + timedelta(1)
        if found := re.fullmatch(rf"(?:this |next )?({'|'.join(DAYS)})", text):
            return today + timedelta((DAYS.index(found[1]) - today.weekday() - 1) % 7 + 1)
        return None
    number = ORDER.get(day) or int(re.sub(r"\D", "", day))
    month = MONTHS.index(month) + 1
    try:
        return date(int(year), month, number) if year else _next(today, lambda y: date(y, month, number))
    except ValueError:
        return None


def plain_time(text):
    """Makes "4 p.m." and "half past four" easy to read."""
    text = re.sub(r"\b([ap])\.? ?m\b\.?", r"\1m", digits(text.lower()))
    text = re.sub(r"\bo'?clock\b", "", text)
    text = re.sub(r"\bhalf past (\d+)\b", r"\1:30", text)
    text = re.sub(r"\b(?:a )?quarter past (\d+)\b", r"\1:15", text)
    text = re.sub(r"\b(?:a )?quarter to (\d+)\b", lambda f: f"{(int(f[1]) - 2) % 12 + 1}:45", text)
    return re.sub(r"\s+", " ", text).strip()


CLOCK = r"(\d{1,2})(?::(\d\d)| (\d\d))? ?(am|pm)?"


def the_time(text, morning=False):
    """(hour, minute, sure) from "7:30 pm" or "noon". `sure` is False when it could be morning or evening."""
    text = plain_time(text)
    if text in ("noon", "midday", "midnight"):
        return (0 if text == "midnight" else 12), 0, True
    found = re.fullmatch(CLOCK + r"(?: in the (morning|afternoon|evening)| at (night))?", text)
    if not found:
        return None
    hour, minute = int(found[1]), int(found[2] or found[3] or 0)
    half = found[4] or {"morning": "am", "afternoon": "pm", "evening": "pm", "night": "pm"}.get(found[5] or found[6])
    if hour > 23 or minute > 59 or (half and not 1 <= hour <= 12):
        return None
    if half:
        return hour % 12 + 12 * (half == "pm"), minute, True
    return hour, minute, hour > 12 or hour == 0 or (morning and hour < 12)


def when(text, now):
    """Finds the moment in "call mum tomorrow at 4". Gives (moment, the rest), or (None, text)."""
    text, day, clock, part = plain_time(text), None, None, ""
    if found := re.search(r"\bin ((?:\d|an?\b|half|couple).*?(?:second|minute|hour)s?(?: and (?:a half|(?:\d+|an?) (?:minute|second)s?))?)\b", text):
        if seconds := length(found[1]):
            return now + timedelta(seconds=seconds), _rest(text, found)
    if found := re.search(rf"\b(?:on )?(today|tonight|tomorrow|(?:this |next )?(?:{'|'.join(DAYS)})|{MONTH} (?:the )?{NTH})(?: (morning|afternoon|evening|night))?\b", text):
        day, name = the_date(found[1], now.date()), found[1]
        text = _rest(text, found)
        part = "evening" if name == "tonight" or found[4] == "night" else found[4]
    if found := re.search(rf"\bat ({CLOCK}|noon|midday|midnight)(?: in the (?:morning|afternoon|evening)| at night)?(?= |$)", text):
        clock = the_time(found[0][3:])
        text = _rest(text, found)
    if late := re.search(r"\bin the (morning|afternoon|evening)$", text):
        text, part = text[:late.start()].strip(), late[1]
    if clock and not clock[2] and part:
        clock = (clock[0] % 12 + 12 * (part != "morning"), clock[1], True)
    if not day and not clock and not part:
        return None, text
    if not clock:
        clock = ({"afternoon": 14, "evening": 19}.get(part, 9), 0, True)
    hour, minute, sure = clock
    moment = datetime.combine(day or now.date(), now.time(), now.tzinfo).replace(hour=hour, minute=minute, second=0, microsecond=0)
    if not sure:                                    # 4 tomorrow is the afternoon, 9 is the morning
        if day and day != now.date():
            moment += timedelta(hours=12 * (hour < 7))
        else:
            moment = next((m for m in (moment, moment + timedelta(hours=12)) if m > now), moment)
    if moment <= now and not day:
        moment += timedelta(1)
        if not sure and hour < 7:
            moment += timedelta(hours=12)
    return moment, text.strip()


def _rest(text, found):
    return re.sub(r"\s+", " ", text[:found.start()] + " " + text[found.end():]).strip()


def day_name(day, today):
    away = (day - today).days
    return "today" if away == 0 else "tomorrow" if away == 1 else f"on {day:%A}" if 1 < away < 7 else f"on {day:%B} {day.day}"


def clock_name(t):
    return f"{t.hour % 12 or 12}:{t:%M %p}" if t.minute else f"{t.hour % 12 or 12} {t:%p}"


def moon(day):
    """The moon's shape, near enough for looking out of the window."""
    age = ((day - date(2000, 1, 6)).days + 0.25) % 29.530588
    return ["a new moon", "a thin growing crescent", "a half moon, growing", "nearly full", "a full moon", "just past full", "a half moon, shrinking", "a thin shrinking crescent"][round(age / 29.530588 * 8) % 8]
