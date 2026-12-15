#!/usr/bin/env bash
# Night light (hyprsunset). hyprsunset runs all session and follows the schedule
# in ~/.config/hypr/hyprsunset.conf; clicking the bar icon overrides it until the
# next scheduled change.
#   nightlight.sh status  -> JSON for waybar
#   nightlight.sh toggle  -> warm <-> normal now
TEMP=4000
cur=""
if pgrep -x hyprsunset >/dev/null; then
    out=$(hyprctl hyprsunset temperature 2>/dev/null)
    [[ "$out" =~ ^[0-9]+$ ]] && cur=$out      # anything else is an error message, not a temperature
fi
case "${1:-status}" in
    toggle)
        pgrep -x hyprsunset >/dev/null || { hyprsunset >/dev/null 2>&1 & disown; sleep 0.5; }
        if [[ -n "$cur" && "$cur" -lt 6000 ]]; then hyprctl hyprsunset identity >/dev/null
        else hyprctl hyprsunset temperature "$TEMP" >/dev/null; fi
        pkill -RTMIN+9 -x waybar ;;
    *)
        if [[ -n "$cur" && "$cur" -lt 6000 ]]; then
            echo '{"text": "󰖔", "class": "on", "tooltip": "Night light on (click to turn off)"}'
        else
            echo '{"text": "󰖨", "class": "off", "tooltip": "Night light off (click to turn on)"}'
        fi ;;
esac
