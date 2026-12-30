# Putting Rocky on the Raspberry Pi

For a Raspberry Pi 4. Follow it from top to bottom. **None of this has run on a real Pi yet**, so expect to fix a thing or two.

You need: the Pi, its power supply, a microSD card (32 GB is plenty), a computer with a card reader, and Wi-Fi.

## 1. Make the SD card

1. Install [Raspberry Pi Imager](https://www.raspberrypi.com/software/) on your computer.
2. Choose **Raspberry Pi 4**, then **Raspberry Pi OS (64-bit)**, the full one with a desktop, then your card.
3. When it offers settings, set the name of the Pi to `rocky`, pick a username and password, enter your Wi-Fi, and switch on **SSH**.
4. Write the card, put it in the Pi and power it on. The first start takes a few minutes.

## 2. Get onto the Pi

In a terminal on your computer (PowerShell on Windows), using the username you picked:

```
ssh yourname@rocky.local
```

A keyboard and screen plugged into the Pi work too.

## 3. Download Rocky and set it up

On the Pi:

```
sudo apt update && sudo apt install -y git
git clone https://github.com/Sen-Y/Personal-Tracking-Desk-Robot.git
cd Personal-Tracking-Desk-Robot/software
bash pi/setup.sh
sudo reboot
```

The setup takes a while. It installs what Rocky needs, downloads the voice models, and switches on the pins for the screen, servos and speaker. This also turns off sound over HDMI and the headphone jack.

## 4. Copy your private things over

These are never on GitHub.

**Keys.** On the Pi, run `nano ~/.config/rocky/keys.env`, paste each key after its `=`, then press Ctrl+O, Enter, Ctrl+X. Without keys Rocky still works offline.

**Sound effects.** From PowerShell on your Windows computer:

```
scp "$HOME\.config\rocky\sounds\*.wav" yourname@rocky.local:.config/rocky/sounds/
```

## 5. Wire the parts

**Switch the Pi off and unplug it before connecting anything.** Have someone who knows electronics check the wiring before you power it. Go by the labels printed on your own parts.

| Part | Its pin | Pi pin (GPIO) |
|---|---|---|
| Speaker amp (NS4168) | VCC | 4 (5 V) |
| | GND | 39 |
| | BCLK | 12 (18) |
| | LRCLK or WS | 35 (19) |
| | SDATA or DIN | 40 (21) |
| Screen | VCC | 1 (3.3 V) |
| | GND | 6 |
| | DIN | 19 (10) |
| | CLK | 23 (11) |
| | CS | 24 (8) |
| | DC | 22 (25) |
| | RST | 13 (27) |
| | BL | 16 (23) |
| Touch sensor (TTP223) | VCC | 17 (3.3 V, never 5 V) |
| | GND | 9 |
| | signal | 37 (26) |
| Pan servo | signal | 32 (12) |
| Tilt servo | signal | 33 (13) |

- **Servo power:** give the servos their own 5 V supply, not the Pi's, and join its ground to a Pi ground pin.
- **Amp CTRL pin:** some boards have one. It can mute the amp, so check the seller's notes. If there is no sound, this is the first thing to look at.
- **Camera:** its ribbon goes in the camera port. **Microphone:** any USB port.

## 6. Check it

```
cd ~/Personal-Tracking-Desk-Robot/software
bash pi/check.sh
speaker-test -c 2 -t wav -l 1
```

Every line should say `ok`.

## 7. Start Rocky

Switch on the parts one at a time, so you know which one has a problem. Stop it with Ctrl+C before the next.

```
source ~/rocky-env/bin/activate
python -m rocky --quiet --share                      # camera and face, typing in the page
python -m rocky --quiet --share --voice              # add the microphone and speaker
python -m rocky --quiet --share --voice --screen     # add its own screen
python -m rocky --quiet --share --voice --screen --servos   # add the motors
```

Open the link it prints on your computer. Anyone on your Wi-Fi with that link can see the camera, so keep it private.

**Servos, the first time:** do it **before fitting the horns** (the little arms). In the page, turn off Follow me and turn Motors on, so the servos go to their middle. Press STOP, unplug the servo power, fit the horns pointing straight ahead, then try small moves. If one turns the wrong way, tick its "wrong way" box. Keep fingers clear.

## 8. Start by itself

Once it all works:

```
python -m rocky.autostart --share --voice --screen --servos
journalctl --user -u rocky -f        # its link and any problems
```

`python -m rocky.autostart off` undoes it.

## Later updates

```
cd ~/Personal-Tracking-Desk-Robot && git pull
bash software/pi/setup.sh
systemctl --user restart rocky
```

## If something is wrong

| What happens | Try |
|---|---|
| No sound | `aplay -l` should list the amp. Check its CTRL pin and three signal wires. |
| Too quiet | Say "volume up", or use the volume icon on the Pi's desktop. |
| It can't hear you | Unplug and replug the USB microphone, then run `pi/check.sh`. |
| Screen stays dark | Check its eight wires. Upside down: add `--upside-down`. |
| Motors don't move | They always start switched off. Say "turn on the motors". |
| You want the old boot settings | `sudo cp /boot/firmware/config.txt.before-rocky /boot/firmware/config.txt` |

Copy any error into Claude as it is.

## Status and next steps

Last checked on the Pi with the camera, touch sensor and tracking page connected.

**Working:** the Pi, the camera (`rpicam-still` and the tracking page), the touch sensor on GPIO 26 (pin 37), and the setup and check scripts.

**Not yet tested:**
- **Speaker:** the first speaker smelled and buzzed, so it's disconnected. Fit a replacement (4 to 8 ohm, about 3 W), check its wiring, and test quietly with `speaker-test -c 2 -t wav -l 1`. Turn the Pi off before changing any wires.
- **Microphone:** not connected yet. Plug it in, then run `bash pi/check.sh`.
- **Screen:** not connected yet.
- **Servos:** measure them before fitting the horns. Power them from their own 5 V supply, with grounds joined.

Before powering up, check that no two pins touch and that the speaker is connected to the amp's + and − terminals.
