#!/usr/bin/env bash
# Night light (hyprsunset). hyprsunset runs all session and follows the schedule
# in ~/.config/hypr/hyprsunset.conf; clicking the bar icon overrides it until the
# next scheduled change.
#   nightlight.sh status  -> JSON for waybar
#   nightlight.sh toggle  -> warm <-> normal now
#   nightlight.sh on|off
# "Off" is temperature 6500 (neutral), never `identity`: after identity,
# hyprsunset keeps reporting the old warm temperature, so the state can't be read.
WARM=$(cat ~/.config/hypr/nightlight-temp 2>/dev/null || echo 4000)   # set by the Display panel's warmth slider
NEUTRAL=6500
ipc() { timeout 2 hyprctl hyprsunset "$@" 2>/dev/null; }

ensure_running() {
    pgrep -x hyprsunset >/dev/null && return
    (setsid hyprsunset >/dev/null 2>&1 &)
    for _ in 1 2 3 4 5 6 7 8 9 10; do
        [[ "$(ipc temperature)" =~ ^[0-9]+$ ]] && return
        sleep 0.2
    done
}

current() {   # prints the temperature, or nothing if hyprsunset isn't answering
    pgrep -x hyprsunset >/dev/null || return
    local t; t=$(ipc temperature)
    [[ "$t" =~ ^[0-9]+$ ]] && echo "$t"
}

set_temp() { ensure_running; ipc temperature "$1" >/dev/null; pkill -RTMIN+9 -x waybar; }

case "${1:-status}" in
    on)  set_temp "$WARM" ;;
    off) set_temp "$NEUTRAL" ;;
    toggle)
        t=$(current)
        if [[ -n "$t" && "$t" -lt 6000 ]]; then set_temp "$NEUTRAL"; else set_temp "$WARM"; fi ;;
    *)
        t=$(current)
        if [[ -n "$t" && "$t" -lt 6000 ]]; then
            printf '{"text": "󰖔", "class": "on", "tooltip": "Night light on (%sK) · click to turn off"}\n' "$t"
        else
            echo '{"text": "󰖨", "class": "off", "tooltip": "Night light off · click to turn on"}'
        fi ;;
esac
