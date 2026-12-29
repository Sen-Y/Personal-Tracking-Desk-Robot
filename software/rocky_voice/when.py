"""Understands times the way people say them: "tomorrow at half past nine", "in twenty minutes", "on Friday at noon"."""
import re
from datetime import timedelta

ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
VALUES = {**{w: i for i, w in enumerate(ONES)}, **{w: (i + 2) * 10 for i, w in enumerate(TENS)}}
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
MONTHS = "january february march april may june july august september october november december".split()
ORDINALS = {w: i + 1 for i, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth "
                                           "seventeenth eighteenth nineteenth twentieth".split())} | {"thirtieth": 30}
UNIT = {"second": 1, "minute": 60, "hour": 3600, "day": 86400, "week": 604800}


def digits(text):
    """ "twenty five" becomes "25", "seven thirty" becomes "7 30", "oh five" becomes "05"."""
    small, tens = "|".join(ONES[1:10]), "|".join(TENS)
    text = re.sub(rf"\b(\d+|{'|'.join(ONES[1:])}) hundred(?: and)?(?: ({tens})(?:[ -]({small}))?| ({'|'.join(ONES[1:])}))?\b",
                  lambda m: str((int(m[1]) if m[1].isdigit() else VALUES[m[1]]) * 100 + sum(VALUES[g] for g in m.groups()[1:] if g)), text)
    text = re.sub(rf"\b({tens})[ -]({'|'.join(list(ORDINALS)[:9])})\b", lambda m: f"{VALUES[m[1]] + ORDINALS[m[2]]}th", text)
    text = re.sub(rf"\b({tens})[ -]({small})\b", lambda m: str(VALUES[m[1]] + VALUES[m[2]]), text)
    text = re.sub(rf"\b(?:oh|o) ({small})\b", lambda m: f"0{VALUES[m[1]]}", text)
    text = re.sub(r"\b(" + "|".join(VALUES) + r")\b", lambda m: str(VALUES[m[1]]), text)
    months = "|".join(MONTHS)
    return re.sub(rf"(?<=\b)((?:{months})(?: the)?) ({'|'.join(ORDINALS)})\b", lambda m: f"{m[1]} {ORDINALS[m[2]]}", text)


def day_of(text, now):
    """(date, the words that said it) or None."""
    if m := re.search(r"\bday after tomorrow\b", text):
        return now.date() + timedelta(days=2), m[0]
    if m := re.search(r"\b(today|tonight|this (?:morning|afternoon|evening))\b", text):
        return now.date(), "today"
    if m := re.search(r"\btomorrow\b", text):
        return now.date() + timedelta(days=1), m[0]
    if m := re.search(rf"\b(?:on |this |next |coming )*({'|'.join(DAYS)})s?\b", text):
        ahead = (DAYS.index(m[1]) - now.weekday()) % 7 or 7
        return now.date() + timedelta(days=ahead), m[0]
    names = "|".join(f"{m}|{m[:3]}" for m in MONTHS)
    m = re.search(rf"\b(?:on )?(?:the )?({names}) (?:the )?(\d{{1,2}})(?:st|nd|rd|th)?\b", text)
    n = None if m else re.search(rf"\b(?:on )?(?:the )?(\d{{1,2}})(?:st|nd|rd|th)? (?:of )?({names})\b", text)
    if m or n:
        month, number = (m[1], m[2]) if m else (n[2], n[1])
        month = next(i for i, name in enumerate(MONTHS, 1) if name[:3] == month[:3])
        try:
            day = now.date().replace(month=month, day=int(number))
            return (day if day >= now.date() else day.replace(year=day.year + 1)), (m or n)[0]
        except ValueError:
            return None
    return None


def find(text, now, morning=False, bare=False):
    """(moment, the text without the time in it), or (None, text) when no time was said.

    `morning` prefers the morning when am or pm wasn't said, for alarms.
    `bare` also takes a lone number as a time, for answers to "when?".
    """
    whole = text = re.sub(r"\s+", " ", digits(re.sub(r"\b([ap]) ?m\b", r"\1m", text.replace(":", " ")))).strip()
    text = re.sub(r"\b(?:an? )?half (?:an )?hour\b", "30 minutes", text)
    text = re.sub(r"\b(an|1|\d+) hours? and a half\b", lambda m: f"{(1 if m[1] == 'an' else int(m[1])) * 60 + 30} minutes", text)
    text = re.sub(r"\b(\d+) and a half hours\b", lambda m: f"{int(m[1]) * 60 + 30} minutes", text)
    text = re.sub(r"\ban? couple(?: of)?\b", "2", text)
    amount = r"(?:\d+|an?) (?:second|minute|hour|day|week)s?"
    if m := re.search(rf"\b(?:in |after )({amount}(?: and {amount}| {amount})*)\b|\b({amount}(?: and {amount})*) from now\b", text):
        seconds = sum((1 if n in ("a", "an") else int(n)) * UNIT[u] for n, u in re.findall(r"(\d+|an?) (second|minute|hour|day|week)s?", m[0]))
        if seconds <= 366 * 86400:
            return now + timedelta(seconds=seconds), _rest(text, m[0])
    text = re.sub(r"\bhalf past (\d+)\b", r"\1 30", text)
    text = re.sub(r"\b(?:a )?quarter (?:past|after) (\d+)\b", r"\1 15", text)
    text = re.sub(r"\b(?:a )?quarter (?:to|before) (\d+)\b", lambda m: f"{(int(m[1]) - 2) % 12 + 1} 45", text)
    text = re.sub(r"\b(\d+)(?: minutes?)? past (\d+)\b", lambda m: f"{m[2]} {int(m[1]):02}", text)
    text = re.sub(r"\b(?:at )?(\d+) minutes? to (\d+)\b", lambda m: f"at {(int(m[2]) - 2) % 12 + 1} {60 - int(m[1]):02}" if 0 < int(m[1]) < 60 else m[0], text)
    text = re.sub(r"\b(?:at|by) (\d+) to (\d+)\b", lambda m: f"at {(int(m[2]) - 2) % 12 + 1} {60 - int(m[1]):02}" if 0 < int(m[1]) < 60 else m[0], text)
    text = re.sub(r"\b(?:at )?noon\b", "at 12 00 pm", text)
    text = re.sub(r"\b(?:at )?midnight\b", "at 12 00 am", text)
    day = day_of(text, now)
    part = re.search(r"\b(?:in the |this |tomorrow |at )?(morning|afternoon|evening|night|tonight)\b", text)
    mark = r"(?: ?(am|pm|o'?clock))"
    m = re.search(rf"\b(?:at |by |around |for )?(\d{{1,2}})(?: (\d{{2}}))?{mark}(?!\w)", text) or re.search(r"\b(?:at|by|around)(?: about)? (\d{1,2})(?: (\d{2}))?()\b(?! (?:percent|minutes|hours))", text)
    if not m and (bare or morning or day or part):
        m = re.search(r"(?:^|\bfor |\b(?:tomorrow|today|tonight|" + "|".join(DAYS) + r") )(\d{1,2})(?: (\d{2}))?()\b", text) if not bare else re.search(r"\b(\d{1,2})(?: (\d{2}))?()\b", text)
    if not m:
        if day and day[1] != "today" or part and part[1] in ("morning", "afternoon", "evening", "tonight"):     # a day, but no time
            hour = {"morning": 9, "afternoon": 14, "evening": 19, "tonight": 20, "night": 20}.get(part[1] if part else "", 9)
            moment = now.replace(hour=hour, minute=0, second=0, microsecond=0)
            if day:
                moment = moment.replace(year=day[0].year, month=day[0].month, day=day[0].day)
            elif moment <= now:
                moment += timedelta(days=1)
            if moment <= now:
                return None, whole
            return moment, _rest(text, part and part[0], day and day[1], "today", "tonight")
        return None, whole
    hour, minute, half = int(m[1]), int(m[2] or 0), (m[3] or "").replace("'", "").replace("oclock", "")
    if hour > 23 or minute > 59 or (half and not 1 <= hour <= 12):
        return None, whole
    said = part[1] if part else ""
    if not half and said:
        half = "am" if said == "morning" or (said in ("night", "tonight") and (hour == 12 or hour < 5)) else "pm"
    if half and hour <= 12:
        hour = hour % 12 + (12 if half == "pm" else 0)
    moment = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    unclear = not half and 1 <= hour <= 12
    if day:
        moment = moment.replace(year=day[0].year, month=day[0].month, day=day[0].day)
        if unclear and (hour == 12 or (hour < 7 and not morning) or (morning and hour < 4) or moment <= now):
            moment = moment.replace(hour=hour % 12 + 12)
    else:
        if unclear and hour == 12:
            moment = moment.replace(hour=0) + timedelta(days=1)
        early = moment
        if moment <= now:
            moment += timedelta(days=1)
        if unclear and not (morning and 4 <= hour <= 11):       # whichever comes next, but not in the middle of the night
            other = early.replace(hour=hour % 12 + 12, day=now.day, month=now.month, year=now.year)
            if now < other < moment:
                moment = other
            if moment.hour < 6 and moment - now > timedelta(hours=4):
                moment = moment.replace(hour=moment.hour + 12)
    if said in ("night", "tonight") and moment.hour < 5 and moment <= now:
        moment += timedelta(days=1)             # midnight tonight is really tomorrow
    if moment <= now:
        return None, whole
    return moment, _rest(text, m[0], part and part[0], day and day[1], "today", "tonight")


def _rest(text, *used):
    for words in used:
        if words:
            text = re.sub(rf"(?<!\w){re.escape(words.strip())}(?!\w)", " ", text, count=1)
    return re.sub(r"\s+", " ", text).strip()


def clock(moment):
    return f"{moment.hour % 12 or 12}{f':{moment:%M}' if moment.minute else ''} {moment:%p}"


def said(moment, now):
    """ "at 4 PM", "tomorrow at 9 AM", "on Friday at noon"."""
    days = (moment.date() - now.date()).days
    day = "" if days == 0 else "tomorrow " if days == 1 else f"on {moment:%A} " if days < 7 else f"on {moment:%B} {moment.day} "
    return f"{day}at {clock(moment)}"
