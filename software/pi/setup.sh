#!/usr/bin/env bash
# Gets a Raspberry Pi 4 ready for Rocky. Safe to run again. See PI_SETUP.md.
#   bash pi/setup.sh                 everything
#   bash pi/setup.sh --config-only   just the lines in config.txt
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"         # the software folder
CONFIG="${ROCKY_BOOT_CONFIG:-/boot/firmware/config.txt}"
VENV="${ROCKY_VENV:-$HOME/rocky-env}"
PRIVATE="$HOME/.config/rocky"
MARK="# --- Rocky"

say() { printf '\n== %s\n' "$*"; }
stop() { printf '\n%s\n' "$*" >&2; exit 1; }

[ "$(id -u)" != 0 ] || stop "Run this as your normal user, without sudo. It asks for the password itself."
[ -f "$CONFIG" ] || stop "No $CONFIG here. Run this on the Raspberry Pi itself."

boot_config() {
    say "Switching on the screen, servo and speaker pins"
    local sudo=sudo
    [ -w "$CONFIG" ] && sudo=""
    [ -f "$CONFIG.before-rocky" ] || $sudo cp "$CONFIG" "$CONFIG.before-rocky"
    # The headphone jack and HDMI sound share hardware or steal the speaker's place, so both go off.
    $sudo sed -i -E 's/^dtparam=audio=on/dtparam=audio=off/; /^dtoverlay=vc4-kms-v3d/{/noaudio/!s/$/,noaudio/}' "$CONFIG"
    if grep -qF "$MARK" "$CONFIG"; then
        echo "Already there."
        return
    fi
    # The empty dtoverlay= ends any earlier one, so the dtparam lines mean the board itself.
    $sudo tee -a "$CONFIG" >/dev/null <<LINES

$MARK
[all]
dtoverlay=
dtparam=spi=on
dtparam=audio=off
dtoverlay=pwm-2chan,pin=12,func=4,pin2=13,func2=4
dtoverlay=max98357a,no-sdmode
$MARK end
LINES
    echo "Added. The old file is saved as $CONFIG.before-rocky"
}

if [ "${1:-}" = "--config-only" ]; then
    boot_config
    exit 0
fi

[ "$(uname -m)" = aarch64 ] || stop "Rocky needs the 64-bit Raspberry Pi OS."

say "Installing system packages"
sudo apt-get update
sudo apt-get install -y python3-venv python3-picamera2 python3-opencv python3-numpy python3-pil python3-segno \
    python3-scipy python3-requests libportaudio2 alsa-utils

say "Installing Rocky's Python packages into $VENV"
# --system-site-packages lets it use the camera and OpenCV installed above.
[ -x "$VENV/bin/python" ] || python3 -m venv --system-site-packages "$VENV"
list="$(mktemp)"
# OpenCV comes from apt: a second copy from pip can clash with the camera.
grep -hvE '^(opencv|-r)' "$HERE/requirements.txt" "$HERE/rocky_voice/requirements.txt" > "$list"
"$VENV/bin/pip" install -r "$list" st7789
rm -f "$list"

say "Downloading the offline voice models (about 370 MB)"
(cd "$HERE" && "$VENV/bin/python" -m rocky_voice.download)

boot_config

say "Preparing the private folder"
mkdir -p "$PRIVATE/sounds"
chmod 700 "$PRIVATE"
if [ ! -f "$PRIVATE/keys.env" ]; then
    printf 'ANTHROPIC_API_KEY=\nGROQ_API_KEY=\nGOOGLE_TTS_KEY=\n' > "$PRIVATE/keys.env"
    chmod 600 "$PRIVATE/keys.env"
    echo "Put your keys in $PRIVATE/keys.env"
fi

say "Done. Now restart:  sudo reboot"
echo "Then check the parts:  bash $HERE/pi/check.sh"
