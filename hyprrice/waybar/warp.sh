#!/bin/bash
# Cloudflare WARP toggle for Waybar. Click toggles; signal 10 refreshes instantly.
# "Always On" reflects the on/off switch immediately; "status" lags a few seconds.

wanted() { warp-cli --accept-tos settings 2>/dev/null | grep -q 'Always On: true'; }
state()  { warp-cli --accept-tos status 2>/dev/null | sed -n 's/^Status update: //p' | head -1; }
refresh() { pkill -RTMIN+10 waybar; }

case "$1" in
    toggle)
        if wanted; then warp-cli --accept-tos disconnect >/dev/null; goal=Disconnected
        else            warp-cli --accept-tos connect >/dev/null;    goal=Connected; fi
        refresh
        # Wait for the status to settle, then refresh the bar and notify.
        (
            for _ in $(seq 15); do
                sleep 1
                [ "$(state)" = "$goal" ] && break
            done
            refresh
            if [ "$(state)" = "$goal" ]; then
                [ "$goal" = Connected ] && msg="WARP connected" || msg="WARP disconnected"
                notify-send -a "Cloudflare WARP" -i network-vpn -h string:x-dunst-stack-tag:warp "$msg"
            else
                notify-send -a "Cloudflare WARP" -i network-vpn -u critical -h string:x-dunst-stack-tag:warp \
                    "WARP didn't ${goal,,}" "Status: $(state)"
            fi
        ) >/dev/null 2>&1 &
        ;;
    status)
        s=$(state)
        if [ -z "$s" ]; then
            echo '{"text": "󰖂", "class": "off", "tooltip": "WARP: service not running"}'
        elif wanted; then
            if [ "$s" = "Connected" ]; then
                echo '{"text": "󰖂", "class": "on", "tooltip": "WARP: connected"}'
            else
                echo '{"text": "󰖂", "class": "connecting", "tooltip": "WARP: connecting…"}'
            fi
        else
            echo '{"text": "󰖂", "class": "off", "tooltip": "WARP: off"}'
        fi
        ;;
esac
