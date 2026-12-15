#!/usr/bin/env bash
# Low-battery warnings: a notification at 20% and an urgent one at 10%,
# once each per discharge (re-armed when you plug in).
BAT=$(ls -d /sys/class/power_supply/BAT* 2>/dev/null | head -1)
[[ -n "$BAT" ]] || exit 0
warned=100
while :; do
    cap=$(<"$BAT/capacity") status=$(<"$BAT/status")
    if [[ "$status" != "Discharging" ]]; then
        warned=100
    elif (( cap <= 10 && warned > 10 )); then
        notify-send -u critical -a Battery -i battery-caution "Battery critical: ${cap}%" "Plug in now."
        warned=10
    elif (( cap <= 20 && warned > 20 )); then
        notify-send -u normal -a Battery -i battery-low "Battery low: ${cap}%" "Consider plugging in."
        warned=20
    fi
    sleep 60
done
