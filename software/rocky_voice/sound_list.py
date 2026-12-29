"""Every sound effect Rocky has, as: name | seconds | description for ElevenLabs.

They're made once with  python -m rocky_voice.make_sounds  and then play with no internet.
A * after the seconds means it loops smoothly. To change one, edit its line and make it again.
"""
ROBOT = "made by a tiny cute friendly robot, clean synthesized beeps, dry, close, no background noise"

LIST = {
"Robot voice": """
chirp | 0.6 | One quick bright rising chirp
chirp_happy | 0.9 | Three cheerful quick rising chirps
chirp_excited | 1.2 | Fast excited burst of bouncing high chirps
chirp_curious | 0.8 | Two inquisitive chirps, the second bending upward like a question
chirp_confused | 1.1 | Wobbly puzzled warble that goes up, down and up
chirp_sad | 1.2 | Slow drooping sad chirp sliding downward
chirp_worried | 1 | Nervous trembling short chirps
chirp_annoyed | 0.8 | Short grumpy low buzzy chirps
chirp_shy | 0.8 | Very soft small bashful chirp
chirp_proud | 1.1 | Confident little three note fanfare chirp
chirp_surprised | 0.6 | Sudden high pitched startled chirp
chirp_love | 1.2 | Warm affectionate cooing warble
chirp_sleepy | 1.3 | Slow drowsy fading low chirp
chirp_scared | 0.8 | Quick frightened high squeak
chirp_cheeky | 1 | Playful teasing chirps, low high low
chirp_yes | 0.6 | Two quick agreeing beeps, low then high
chirp_no | 0.6 | Two quick refusing beeps, high then low
chirp_hello | 0.9 | Friendly greeting chirp, two notes like hello
chirp_goodbye | 1.1 | Friendly farewell chirp, two falling notes like bye bye
chirp_thanks | 0.8 | Grateful gentle two note chirp
babble | 2 | Chatty robot talking to itself in fast random beeps and warbles
giggle | 1.1 | Cute electronic giggle, fast stuttering high beeps
laugh | 1.6 | Hearty electronic laugh in bouncing beeps
evil_laugh | 1.8 | Playful villain laugh in low electronic warbles
gasp | 0.6 | Short electronic gasp, rising airy tone
sigh | 1.2 | Long electronic sigh, falling airy tone
phew | 1 | Relieved airy whistle falling in pitch
yawn | 1.8 | Sleepy electronic yawn rising then falling slowly
snore | 2.5 | Gentle electronic snore, low purr in then soft whistle out
sneeze | 1 | Cute electronic sneeze with small build up and a burst
hiccup | 0.5 | Single tiny electronic hiccup
gulp | 0.5 | Nervous cartoon gulp
hmm | 0.9 | Thoughtful low electronic hum like hmm
aha | 0.8 | Bright electronic aha, two notes with a discovery feeling
uh_oh | 0.9 | Two worried falling electronic notes like uh oh
ooh | 0.9 | Impressed electronic ooh, smooth rise and fall
huh | 0.5 | Short puzzled electronic huh rising at the end
whimper | 1.3 | Tiny pleading electronic whimper
grumble | 1.3 | Low grumpy electronic mumbling
purr | 2 | Soft contented electronic purr
shiver | 1.1 | Cold shivering electronic tremble
kiss | 0.5 | Cute quick kiss smack
raspberry | 0.9 | Silly blowing raspberry
hum | 2.5 | Relaxed absent minded humming of a few gentle notes
hum_tune | 5 | Happy little melody hummed softly
whistle | 1.2 | Short cheerful whistle
whistle_tune | 5 | Carefree whistled melody
sing | 4 | Sweet little song in la la la style electronic notes
beatbox | 4 | Funky beatbox rhythm in electronic clicks and thumps
""",
"What it's doing": """
boot | 2 | Friendly small robot powering on, rising hum then two bright notes
shutdown | 1.8 | Friendly small robot powering off, falling notes fading to silence
wake | 1 | Gentle bright rising wake up chime, two soft notes
sleep | 1.4 | Soft falling lullaby chime, three slow notes
listening | 0.6 | Two quick clear rising beeps, like a voice assistant starting to listen
heard | 0.5 | Very short soft double tick, message received
thinking | 3* | Quiet gentle computing sound, soft slow bubbling electronic notes
working | 3* | Soft busy robot processing, light quick ticks and tiny whirs
mic_on | 0.5 | Soft switch click with a small rising tone
mic_off | 0.5 | Soft switch click with a small falling tone
camera_on | 0.9 | Camera lens zooming, small motor whir then one beep
camera_off | 0.6 | Small lens closing click and a low soft beep
online | 0.9 | Connected chime, two clear rising notes
offline | 0.9 | Disconnected chime, two muted falling notes
error | 0.8 | Soft low error buzz, two short notes, not harsh
glitch | 0.9 | Digital glitch stutter with broken bits
saved | 0.6 | Soft confirming pop and a bright note, saved
forgotten | 0.8 | Quick soft whoosh erasing something away
volume | 0.5 | Single clean soft bloop
update | 1.5 | Upgrade complete, quick rising sparkling scale
sees_you | 0.7 | Delighted recognition blip, quick rising trill
lost_you | 1 | Two clear questioning electronic beeps, rising, like a robot asking where are you
""",
"Moving": """
servo_turn | 0.8 | Small robot servo motor turning smoothly, light whir
servo_nod | 0.7 | Small robot servo nodding twice, two short whirs
servo_shake | 0.9 | Small robot servo shaking side to side quickly
look_around | 1.8 | Small robot looking around, curious servo whirs with pauses
stretch | 1.5 | Small robot stretching, slow servo strain then a relaxed click
dance | 4 | Bouncy tiny robot dance beat, playful and short
bump | 0.8 | Plastic toy bumping into a table, clear knock
""",
"Time": """
timer_start | 0.7 | Kitchen timer being wound up with quick clicks
timer_done | 2 | Cheerful kitchen timer finished, bright ringing bell notes
timer_cancel | 0.6 | Two soft falling notes, cancelled
tick_tock | 2* | Quiet steady clock ticking once per half second
countdown | 0.5 | One clean short countdown beep
countdown_go | 0.9 | One long higher final countdown beep
alarm_gentle | 5* | Gentle morning alarm, soft warm marimba melody
alarm | 4* | Clear friendly alarm clock, repeating bright beeps
alarm_urgent | 3* | Loud insistent alarm, fast repeating beeps
snooze | 1 | Sleepy falling chime, snooze
reminder | 1.1 | Polite reminder chime, two warm bell notes
hour_chime | 2.5 | Grandfather clock bell struck once, long ringing
cuckoo | 1.5 | Cuckoo clock calling twice
focus_start | 1.4 | Calm singing bowl strike, time to focus
break_time | 1.4 | Light happy marimba phrase, time for a break
""",
"Games": """
coin | 1.6 | Metal coin flicked by a thumb, ringing spin in the air, landing on wood
dice | 1.2 | One dice rolling and stopping on a wooden table
dice_many | 1.5 | Several dice shaken and rolled on a wooden table
card_flip | 0.5 | Single playing card flipped, crisp
shuffle | 1.4 | Deck of cards riffle shuffled
spinner | 2.5 | Prize wheel spinning fast, clicking slower and slower to a stop
magic_ball | 1.8 | Mysterious bubbling liquid with a magical shimmer
rock_paper_scissors | 1.5 | Three rhythmic hand claps then a quick swish
drumroll | 2.5 | Tight snare drum roll building up, ending with a cymbal crash
drumroll_long | 3* | Steady tight snare drum roll
tada | 1.6 | Triumphant short brass ta da
correct | 0.9 | Quiz right answer, bright double ding
wrong | 0.9 | Quiz wrong answer, soft funny buzzer
win | 2 | Short victorious retro video game fanfare
lose | 1.8 | Short comical losing retro video game tune falling down
game_start | 1.3 | Retro arcade game start jingle
game_over | 1.8 | Retro arcade game over melody
level_up | 1.3 | Retro video game level up, fast rising arpeggio
point | 0.5 | Retro video game coin pickup ding
jackpot | 2.5 | Slot machine jackpot, bells and coins pouring
hint | 0.8 | Small glowing idea chime
think_music | 8* | Light playful quiz show thinking music, pizzicato strings
""",
"News and weather": """
notification | 0.7 | Soft modern notification, two rounded notes
message | 1 | Phone message alert, two bright bell notes
urgent | 1.2 | Attention tone, three firm quick notes, not scary
event | 1 | Calendar event chime, three friendly notes
todo_done | 0.7 | Pen tick on paper with a small bright ding
weather_sun | 2 | Bright sunny morning birds with a warm chime
weather_rain | 2.5 | Light rain starting on a window
weather_storm | 3 | Distant rolling thunder
weather_wind | 2.5 | Gust of wind passing by
weather_snow | 1.8 | Delicate icy twinkling bells
""",
"Reactions": """
sparkle | 1.2 | Magical twinkling sparkle
hearts | 1.2 | Dreamy harp glissando, falling in love
mind_blown | 1.8 | Rising sci-fi swell into a soft explosion
dizzy | 1.6 | Cartoon dizzy birds tweeting in a circle
idea | 1 | One bright ringing bell ding
facepalm | 0.6 | Cartoon slap on the forehead
rimshot | 1.3 | Comedy drum rimshot, ba dum tss
sad_trombone | 2.5 | Comedy sad trombone, four falling notes
crickets | 2.5 | Awkward silence, lone crickets chirping
record_scratch | 0.9 | Vinyl record scratch stop
dramatic | 2 | Dramatic orchestra sting, dun dun dun
suspense | 3 | Low suspenseful string tremolo
applause | 2.5 | Small friendly crowd clapping
cheer | 2 | Small crowd cheering happily
aww | 1.5 | Small crowd saying a sweet aww
airhorn | 1.2 | Party air horn blasts
party_horn | 0.9 | Birthday party blower horn unrolling
fireworks | 2.5 | Firework whistling up, popping and crackling
confetti | 1 | Confetti cannon pop with fluttering paper
heartbeat | 2* | Soft steady heartbeat
boing | 0.7 | Cartoon spring boing
pop | 0.5 | Single crisp bubble pop
bubbles | 1.5 | Small bubbles popping underwater
whoosh | 0.8 | Fast airy bright swoosh
slide_up | 0.9 | Slide whistle going up
slide_down | 0.9 | Slide whistle going down
zap | 0.6 | Small electric zap
laser | 0.6 | Retro toy laser shot
power_up | 1.2 | Energy charging up quickly
power_down | 1.3 | Energy draining down slowly to nothing
teleport | 1.3 | Sci-fi teleport shimmer
force_field | 1.5 | Humming energy shield switching on
magic | 1.3 | Magic wand spell with a shimmering tail
spooky | 2.5 | Playful spooky theremin wobble
ghost | 1.8 | Friendly cartoon ghost going woo
sleigh_bells | 2 | Festive sleigh bells jingling
birthday | 3 | Cheerful music box birthday style melody
crunch | 0.8 | Crispy cookie bite
slurp | 0.9 | Cartoon drink slurp through a straw
""",
"Everyday": """
camera_shutter | 0.5 | Camera shutter click
click | 0.5 | Soft button click
typing | 1.8 | Quick typing on a mechanical keyboard
page_turn | 0.7 | Paper page turning
pencil | 1.3 | Pencil writing on paper
door_knock | 0.9 | Three friendly knocks on a wooden door
doorbell | 1.3 | Classic ding dong doorbell
phone_ring | 2 | Old telephone ringing once
cash_register | 1 | Cash register opening, cha ching
bell | 1.2 | Hotel reception desk bell, one ding
kettle | 2 | Kettle beginning to whistle
cat | 1 | Small cat meow
dog | 0.8 | Small dog barking twice
duck | 0.7 | Rubber duck squeaking
rooster | 2 | Rooster crowing in the morning
owl | 1.8 | Owl hooting softly at night
train | 2.5 | Toy steam train, choo choo
rocket | 2.5 | Small rocket launching
""",
"Background": """
rain | 12* | Steady calm rain, relaxing
fireplace | 12* | Cosy crackling fireplace
ocean | 12* | Slow calm ocean waves on a beach
forest | 12* | Quiet forest with gentle birds and leaves
night | 12* | Calm summer night with soft crickets
cafe | 12* | Quiet cafe murmur with gentle cups, no clear words
brown_noise | 10* | Smooth steady soft static noise, like a fan
spaceship | 12* | Spaceship cabin, airy ventilation hiss and faint soft computer beeps
""",
}


def load():
    """{name: (group, seconds, loops, prompt)}"""
    out = {}
    for group, lines in LIST.items():
        for line in lines.strip().splitlines():
            name, seconds, prompt = (p.strip() for p in line.split("|"))
            out[name] = (group, float(seconds.rstrip("*")), "*" in seconds,
                         f"{prompt}, {ROBOT}" if group == "Robot voice" else f"{prompt}. Clean, close, no background noise" if group != "Background" else prompt)
    return out


SOUNDS = load()
