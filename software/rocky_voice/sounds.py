"""Rocky's sound effects: saved files, so they play instantly and with no internet."""
import re

from . import config
from .sound_list import SOUNDS
from .voice import samples

FOLDER = config.HOME / "sounds"

# A strong feeling gets a little noise before the words.
FEELING = dict(happy="chirp_happy", excited="chirp_excited", laughing="giggle", love="chirp_love", curious="chirp_curious",
               confused="chirp_confused", surprised="gasp", sad="chirp_sad", worried="chirp_worried", embarrassed="chirp_shy",
               annoyed="chirp_annoyed", sleepy="yawn", proud="chirp_proud", mischievous="chirp_cheeky", shy="chirp_shy",
               mind_blown="mind_blown", dizzy="dizzy", starstruck="sparkle", grumpy="grumble", relieved="phew", pleading="whimper",
               cheeky="chirp_cheeky", scared="chirp_scared", exhausted="sigh", bored="sigh", error="error")
ALSO = dict(meow="cat", kitty="cat", bark="dog", woof="dog", quack="duck", hoot="owl", clapping="applause", clap="applause",
            snap="click", music="hum_tune", song="sing", tune="hum_tune", joke="rimshot", fart="raspberry", thunder="weather_storm",
            storm="weather_storm", wind="weather_wind", birds="weather_sun", snow="weather_snow", fire="fireplace", campfire="fireplace",
            waves="ocean", beach="ocean", sea="ocean", coffee_shop="cafe", white_noise="brown_noise", noise="brown_noise",
            space="spaceship", trombone="sad_trombone", drum_roll="drumroll", air_horn="airhorn", rim_shot="rimshot", ta_da="tada",
            cash="cash_register", siren="alarm_urgent", robot="babble", dramatic_music="dramatic", scary="spooky", spring="boing",
            phone="phone_ring", telephone="phone_ring", door_bell="doorbell", knock="door_knock", rain_storm="weather_storm")


def find(text):
    """The sound someone means by "a sad trombone", or ""."""
    said = re.findall(r"[a-z]+", text.lower())
    name = "_".join(said)
    for name in (name, name.rstrip("s"), "chirp_" + name):
        if name in SOUNDS or name in ALSO:
            return ALSO.get(name, name)
    return ""


class Sounds:
    def __init__(self, folder=FOLDER):
        self.folder, self.kept = folder, {}

    def has(self, name):
        return name in SOUNDS and (self.folder / f"{name}.wav").exists()

    def get(self, name):
        """(sound, rate), or None if it isn't installed."""
        if name not in self.kept:
            if not self.has(name):
                return None
            self.kept[name] = samples((self.folder / f"{name}.wav").read_bytes())
        return self.kept[name]
