"""Sums, units, dates and the time elsewhere, all worked out on Rocky itself."""
import ast
import operator
import re
from datetime import date, datetime, timedelta

from . import when

DO = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}
UNITS = {}
for kind, sizes in {
    "length": {"millimeter mm millimetre": .001, "centimeter cm centimetre": .01, "meter m metre": 1, "kilometer km kilometre": 1000, "inch inche": .0254, "foot feet ft": .3048,
               "yard": .9144, "mile": 1609.344},
    "weight": {"milligram mg": 1e-6, "gram g": .001, "kilogram kg kilo": 1, "ounce oz": .028349523125, "pound lb": .45359237, "stone": 6.35029318, "ton": 907.18474, "tonne": 1000},
    "volume": {"milliliter ml millilitre": .001, "liter litre l": 1, "teaspoon tsp": .00492892159, "tablespoon tbsp": .0147867648, "cup": .2365882365, "pint": .473176473,
               "quart": .946352946, "gallon": 3.785411784},
    "time": {"second": 1, "minute": 60, "hour": 3600, "day": 86400, "week": 604800, "year": 31557600},
    "speed": {"kilometers per hour kph": 1, "miles per hour mph": 1.609344},
    "data": {"megabyte mb": 1, "gigabyte gb": 1000, "terabyte tb": 1e6},
}.items():
    for names, size in sizes.items():
        first = names.split(" ")[0] if " per hour" not in names else names.rsplit(" ", 1)[0]
        for name in ([first, names.rsplit(" ", 1)[1]] if " per hour" in names else names.split(" ")):
            UNITS[name] = (kind, size, first)
UNITS |= {n: ("heat", n[0], n if n in ("fahrenheit", "celsius") else {"c": "celsius", "f": "fahrenheit"}[n]) for n in ("fahrenheit", "celsius", "f", "c")}
UNITS["centigrade"] = UNITS["celsius"]
PLACES = {"india": "Asia/Kolkata", "mumbai": "Asia/Kolkata", "delhi": "Asia/Kolkata", "japan": "Asia/Tokyo", "china": "Asia/Shanghai", "beijing": "Asia/Shanghai", "korea": "Asia/Seoul",
          "south korea": "Asia/Seoul", "england": "Europe/London", "uk": "Europe/London", "france": "Europe/Paris", "germany": "Europe/Berlin", "spain": "Europe/Madrid",
          "italy": "Europe/Rome", "turkey": "Europe/Istanbul", "california": "America/Los_Angeles", "san francisco": "America/Los_Angeles", "seattle": "America/Los_Angeles",
          "las vegas": "America/Los_Angeles", "texas": "America/Chicago", "houston": "America/Chicago", "dallas": "America/Chicago", "boston": "America/New_York",
          "miami": "America/New_York", "florida": "America/New_York", "washington": "America/New_York", "atlanta": "America/New_York", "philadelphia": "America/New_York",
          "hawaii": "Pacific/Honolulu", "alaska": "America/Anchorage", "egypt": "Africa/Cairo", "nigeria": "Africa/Lagos", "pakistan": "Asia/Karachi", "bangladesh": "Asia/Dhaka",
          "saudi arabia": "Asia/Riyadh", "abu dhabi": "Asia/Dubai", "philippines": "Asia/Manila", "vietnam": "Asia/Ho_Chi_Minh", "thailand": "Asia/Bangkok",
          "new zealand": "Pacific/Auckland", "brazil": "America/Sao_Paulo", "montreal": "America/Toronto"}
HOLIDAYS = {"christmas": (12, 25), "christmas day": (12, 25), "christmas eve": (12, 24), "new year": (1, 1), "new year's": (1, 1), "new year's day": (1, 1), "the new year": (1, 1),
            "new year's eve": (12, 31), "halloween": (10, 31), "valentine's day": (2, 14), "valentines day": (2, 14)}


def tell(value):
    if abs(value) >= 1e15 or (value and abs(value) < 1e-4):
        return f"about {value:.3g}".replace("e+", " times 10 to the power of ").replace("e-", " times 10 to the power of minus ")
    near = round(value, 2 if abs(value) >= 1 else 4)
    text = f"{near:,.4f}".rstrip("0").rstrip(".")
    return text if abs(near - value) < 1e-9 * max(1, abs(value)) else "about " + text


def work_out(node):
    if isinstance(node, ast.Expression):
        return work_out(node.body)
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.UnaryOp) and type(node.op) in DO:
        return DO[type(node.op)](work_out(node.operand))
    if isinstance(node, ast.BinOp) and type(node.op) in DO:
        a, b = work_out(node.left), work_out(node.right)
        if isinstance(node.op, ast.Pow) and (abs(b) > 100 or abs(a) > 1e6):
            raise ValueError("too big")
        return DO[type(node.op)](a, b)
    raise ValueError("not a sum")


def sum_of(text):
    """The answer in words, or None if it isn't a sum."""
    t = when.digits(re.sub(r"(?<=\d),(?=\d{3})", "", text.lower().replace("\u2019", "'")).rstrip(" .?!="))
    asked = re.match(r"^(?:what's|what is|whats|how much is|calculate|work out|what does)\s+", t)
    t = t[asked.end():] if asked else t
    t = re.sub(r"\s+(?:equal|equals|make)$", "", t)
    t = re.sub(r"(\d+) point ((?:\d ?)+)", lambda m: f"{m[1]}.{m[2].replace(' ', '')}" + (" " if m[2].endswith(" ") else ""), t)
    for words, sign in ((r"(?:the )?square root of (\d+(?:\.\d+)?)", r"(\1**0.5)"), (r"(\d+(?:\.\d+)?) ?(?:%|percent) of", r"(\1/100)*"), (r"\bplus\b|\badded to\b", "+"),
                        (r"\bminus\b|\btake away\b", "-"), (r"\b(?:times|multiplied by)\b|(?<=\d) ?x ?(?=\d)|×", "*"), (r"\b(?:divided by|over)\b|÷", "/"),
                        (r"\bsquared\b", "**2"), (r"\bcubed\b", "**3"), (r"\bto the power of\b", "**")):
        t = re.sub(words, sign, t)
    if not re.fullmatch(r"[\d.+\-*/() ]{3,80}", t) or not re.search(r"[+*/]|\d\s*-", t) or not (asked or re.search(r"[+*]|\d\s*[-/]\s*\d", t)):
        return None
    if not asked and re.fullmatch(r"\d+ ?[-/] ?\d+( ?[-/] ?\d+)?", t) and not re.search(r"minus|divided|take away|over", text.lower()):
        return None                         # a date or a score, not a sum
    try:
        return f"That's {tell(float(work_out(ast.parse(t.strip(), mode='eval'))))}."
    except ZeroDivisionError:
        return "Nobody can divide by zero, not even me."
    except (ValueError, SyntaxError, OverflowError, TypeError, RecursionError, MemoryError):
        return None


def unit(name):
    name = name.strip().removeprefix("degrees ").removeprefix("degree ")
    return UNITS.get(name) or UNITS.get(name.removesuffix("s"))


def convert(text):
    t = when.digits(re.sub(r"(?<=\d),(?=\d{3})", "", text.lower().replace("\u2019", "'")).replace("°", " degrees ").strip(" .?!"))
    t = re.sub(r"\s+", " ", re.sub(r"(\d+) point (\d+)", r"\1.\2", t))
    number = r"(an?|half an?|-?\d+(?:\.\d+)?)"
    m = re.fullmatch(rf"how many ([a-z ]+?) (?:are |is )?(?:there )?in {number} ?([a-z ]+)", t)
    to, much, start = (m[1], m[2], m[3]) if m else (None, None, None)
    if not m and (m := re.fullmatch(rf"(?:what's |what is |convert |how much is |how many is )?{number} ?([a-z ]+?) (?:to|in|into) ([a-z ]+)", t)):
        much, start, to = m[1], m[2], m[3]
    if not m or not (a := unit(start)) or not (b := unit(to)) or a[0] != b[0]:
        return None
    n = 1.0 if much in ("a", "an") else 0.5 if much.startswith("half") else float(much)
    if a[0] == "heat":
        value = n if a[1] == b[1] else (n - 32) / 1.8 if a[1] == "f" else n * 1.8 + 32
        return f"That's {tell(round(value, 1))} degrees {b[2]}."
    value = n * a[1] / b[1]
    name = b[2] if abs(value - 1) < 1e-9 or b[2] == "feet" else {"foot": "feet", "inch": "inches"}.get(b[2], b[2] + ("" if b[2].endswith("hour") else "s"))
    return f"That's {tell(value)} {name}."


def _date(name, now):
    name = name.strip().removeprefix("the ") if name.strip() != "the new year" else name.strip()
    if name in HOLIDAYS:
        month, day = HOLIDAYS[name]
        found = date(now.year, month, day)
        return found if found >= now.date() else date(now.year + 1, month, day)
    found = when.day_of(when.digits(name), now)
    return found[0] if found and len(found[1]) >= len(when.digits(name)) - 4 else None


def dates(t, now):
    if m := re.fullmatch(r"how (?:many days|long|much longer)(?: is it| are there| is there| left)? (?:until|till|til|to|before) (.+)", t):
        if day := _date(m[1], now):
            left = (day - now.date()).days
            return "It's today!" if left == 0 else f"{left} day{'s' * (left != 1)}."
    if m := re.fullmatch(r"(?:what|which) (?:day|date)(?: of the week)? (?:is|will be|is it) (.+?)(?: on| this year)?", t):
        if day := _date(m[1], now):
            return f"That's {day:%A, %B} {day.day}{f', {day.year}' if day.year != now.year else ''}."
    return None


def elsewhere(t, now):
    m = re.fullmatch(r"(?:what's|what is|what|tell me) (?:the )?time (?:is it |is it now |right now )?(?:in|over in) (.+?)(?: right now| now)?", t)
    if not m:
        return None
    try:
        from zoneinfo import ZoneInfo, available_timezones
        name = m[1].strip()
        zone = PLACES.get(name) or next((z for z in sorted(available_timezones()) if "/" in z and not z.startswith("Etc") and z.rsplit("/", 1)[1].replace("_", " ").lower() == name), None)
        there = (now if now.tzinfo else now.astimezone()).astimezone(ZoneInfo(zone)) if zone else None
    except Exception:                       # this computer has no list of time zones
        return None
    if not there:
        return None
    day = (there.date() - now.date()).days
    return f"It's {when.clock(there)} in {name.title() if name != 'uk' else 'the UK'}{', tomorrow' if day == 1 else ', yesterday' if day == -1 else ''}."


def answer(t, said, now):
    """`t` is the tidied sentence and `said` the original."""
    return sum_of(said) or convert(said) or dates(t, now) or elsewhere(t, now)
