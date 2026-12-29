#!/usr/bin/env bash
# Says which of Rocky's parts the Pi can see. Changes nothing.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${ROCKY_VENV:-$HOME/rocky-env}/bin/python"

check() {       # name, what to do if it's missing, command
    local name="$1" fix="$2"
    shift 2
    if "$@" >/dev/null 2>&1; then printf '  ok       %s\n' "$name"; else printf '  MISSING  %-14s %s\n' "$name" "$fix"; fi
}
cameras() { rpicam-hello --list-cameras 2>&1 | grep -qE '^ *[0-9]+ :'; }
servos() { [ -w /sys/class/pwm/pwmchip0/export ]; }
speaker() { aplay -l | grep -qi max98357; }
mic() { arecord -l | grep -q '^card'; }

check camera "Check the ribbon cable, with the Pi switched off." cameras
check speaker-amp "Run pi/setup.sh, then restart." speaker
check microphone "Plug in the USB microphone." mic
check screen-pins "Run pi/setup.sh, then restart. (This can't see the screen itself.)" test -e /dev/spidev0.0
check servo-pins "Run pi/setup.sh, then restart. (This can't see the servos themselves.)" servos
check python "Run pi/setup.sh." test -x "$PY"
echo
[ -x "$PY" ] && (cd "$HERE" && "$PY" -m rocky_voice --check)
echo
echo "Hear the speaker:  speaker-test -c 2 -t wav -l 1"
