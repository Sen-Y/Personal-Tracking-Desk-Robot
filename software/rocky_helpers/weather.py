"""The weather, from Open-Meteo. Free, with no account or key. Weather data by Open-Meteo.com (CC BY 4.0)."""
import time
from datetime import datetime

import requests

from rocky_voice.net import net

from . import keep
from .google import NotReady

SKY = {0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Cloudy", 45: "Fog", 48: "Fog", 51: "Drizzle", 53: "Drizzle", 55: "Drizzle",
       56: "Icy drizzle", 57: "Icy drizzle", 61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Icy rain", 67: "Icy rain", 71: "Light snow",
       73: "Snow", 75: "Heavy snow", 77: "Snow", 80: "Showers", 81: "Showers", 82: "Heavy showers", 85: "Snow showers", 86: "Snow showers",
       95: "Thunderstorm", 96: "Thunderstorm", 99: "Thunderstorm"}
PLACE, LAST = "place.json", "weather.json"


def set_town(name, get=requests.get):
    found = _ask(get, "https://geocoding-api.open-meteo.com/v1/search", dict(name=name, count=1)).get("results")
    if not found:
        raise NotReady(f"I couldn't find a town called {name}.")
    p = found[0]
    keep.write(PLACE, dict(name=", ".join(x for x in (p["name"], p.get("admin1"), p.get("country")) if x), lat=p["latitude"], lon=p["longitude"],
                           fahrenheit=p.get("country_code") in ("US", "LR", "BS", "KY", "PW", "FM", "MH")))
    return keep.read(PLACE, {})["name"]


def _ask(get, url, params):
    if not net.up("weather"):
        raise NotReady("I can't get the weather while I'm offline.")
    try:
        answer = get(url, params=params, timeout=(4, 10))
        answer.raise_for_status()
        return answer.json()
    except (requests.RequestException, ValueError):
        net.failed("weather")
        raise NotReady("I can't get the weather right now.") from None


class Weather:
    def __init__(self, get=requests.get, clock=time.monotonic):
        self.get, self.clock, self._last = get, clock, None

    def now(self):
        if self._last and self.clock() - self._last[0] < 900:
            return self._last[1]
        place = keep.read(PLACE, {})
        if not place:
            raise NotReady("I don't know which town you're in yet.")
        d = _ask(self.get, "https://api.open-meteo.com/v1/forecast", dict(
            latitude=place["lat"], longitude=place["lon"], timezone="auto", forecast_days=3, current="temperature_2m,weather_code",
            daily="weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max", hourly="precipitation_probability",
            temperature_unit="fahrenheit" if place["fahrenheit"] else "celsius"))
        try:
            hours = list(zip(d["hourly"]["time"], d["hourly"]["precipitation_probability"]))
            here = d["current"]["time"][:13]
            report = dict(town=place["name"], now=round(d["current"]["temperature_2m"]), sky=SKY.get(d["current"]["weather_code"], "Unknown"),
                          rain_next_hours=[p or 0 for t, p in hours if t[:13] >= here][:4],
                          days=[dict(day=datetime.fromisoformat(t).strftime("%A"), sky=SKY.get(c, "Unknown"), high=round(hi), low=round(lo), rain_chance=r or 0)
                                for t, c, hi, lo, r in zip(d["daily"]["time"], d["daily"]["weather_code"], d["daily"]["temperature_2m_max"],
                                                           d["daily"]["temperature_2m_min"], d["daily"]["precipitation_probability_max"])])
        except (KeyError, TypeError, ValueError):
            raise NotReady("The weather report didn't make sense.") from None
        self._last = (self.clock(), report)
        keep.write(LAST, dict(report, at=time.time()))
        return report

    def last(self):
        """The newest report, however old, with the hours since then: for when there's no internet."""
        try:
            return self.now(), 0
        except NotReady:
            saved = keep.read(LAST, {})
            hours = (time.time() - saved["at"]) / 3600 if saved.get("at") else 1e9
            if saved.get("town") != keep.read(PLACE, {}).get("name") or not 0 <= hours < 48:
                raise
            return saved, hours
