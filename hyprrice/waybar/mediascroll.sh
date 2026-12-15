#!/bin/bash
# Waybar media module. Runs continuously and prints one JSON line per tick.
#   mediascroll.sh         -> status loop (used by waybar "exec")
#   mediascroll.sh toggle|next|previous  -> control the player currently shown
export LC_ALL=C.UTF-8   # count/slice characters, not bytes (system locale is not UTF-8)
WIDTH=35          # visible characters before scrolling kicks in
TICK=0.5          # seconds between updates (scroll speed)
STATE="${XDG_RUNTIME_DIR:-/tmp}/waybar-media-player"

case "${1:-}" in
    toggle|next|previous)
        cmd=${1/toggle/play-pause}
        p=$(cat "$STATE" 2>/dev/null)
        if [[ -n "$p" ]]; then playerctl -p "$p" "$cmd"; else playerctl "$cmd"; fi
        exit ;;
esac

json_escape() { local s=${1//\\/\\\\}; s=${s//\"/\\\"}; s=${s//$'\t'/ }; s=${s//$'\n'/ }; printf '%s' "$s"; }

pos=0 last=""
while :; do
    # one playerctl call: prefer a Playing player, else a Paused one.
    # plasma-browser-integration mirrors the browser, so it only wins if nothing else exists.
    line=$(playerctl -a metadata --format $'{{status}}\t{{playerName}}\t{{artist}}\t{{title}}' 2>/dev/null |
        awk -F'\t' '
            { rank = ($1=="Playing" ? 0 : $1=="Paused" ? 2 : 9) + ($2 ~ /^plasma-browser-integration/ ? 1 : 0) }
            rank < 9 && (best == "" || rank < bestrank) { best = $0; bestrank = rank }
            END { print best }')

    if [[ -z "$line" ]]; then
        : > "$STATE"
        printf '{"text": "", "class": "stopped"}\n'
        last="" pos=0
        sleep 1
        continue
    fi

    IFS=$'\t' read -r status player artist title <<< "$line"
    printf '%s' "$player" > "$STATE"
    if [[ -n "$artist" && -n "$title" ]]; then full="$artist - $title"; else full="$artist$title"; fi
    [[ "$status" == "Paused" ]] && icon="⏸" || icon="▶"

    if [[ "$full" != "$last" ]]; then last=$full pos=0; fi

    if (( ${#full} <= WIDTH )); then
        shown=$full
    else
        padded="$full    "
        plen=${#padded}
        shown="${padded:pos}${padded:0:pos}"
        shown=${shown:0:WIDTH}
        # only scroll while playing
        [[ "$status" == "Playing" ]] && pos=$(( (pos + 1) % plen ))
    fi

    printf '{"text": "%s %s", "class": "%s", "tooltip": "%s"}\n' \
        "$icon" "$(json_escape "$shown")" "${status,,}" "$(json_escape "$full ($player)")"
    sleep "$TICK"
done
