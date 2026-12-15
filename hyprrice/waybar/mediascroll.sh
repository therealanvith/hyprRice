#!/bin/bash
# Waybar media module.
#   mediascroll.sh                       -> status loop (custom/media "exec")
#   mediascroll.sh cover                 -> print album-art path, or nothing (image#cover)
#   mediascroll.sh button <icon>         -> print <icon> only while a player is active (prev/next)
#   mediascroll.sh toggle|next|previous  -> control the player currently shown
# The loop sends SIGRTMIN+$SIG to waybar when the cover or visibility changes,
# so the cover and buttons only re-run then instead of polling.
export LC_ALL=C.UTF-8   # count/slice characters, not bytes (system locale is not UTF-8)
WIDTH=35          # visible characters before scrolling kicks in
TICK=0.5          # seconds between updates (scroll speed)
SIG=8             # must match "signal" of image#cover, custom/prev, custom/next
RUN="${XDG_RUNTIME_DIR:-/tmp}/waybar-media"
mkdir -p "$RUN"

case "${1:-}" in
    toggle|next|previous)
        cmd=${1/toggle/play-pause}
        p=$(cat "$RUN/player" 2>/dev/null)
        if [[ -n "$p" ]]; then playerctl -p "$p" "$cmd"; else playerctl "$cmd"; fi
        exit ;;
    cover)
        c=$(cat "$RUN/cover" 2>/dev/null)
        [[ -n "$c" && -s "$c" ]] && printf '%s\n' "$c"
        exit 0 ;;
    button)
        [[ -s "$RUN/player" ]] && printf '%s\n' "$2"
        exit 0 ;;
esac

json_escape() { local s=${1//\\/\\\\}; s=${s//\"/\\\"}; s=${s//$'\t'/ }; s=${s//$'\n'/ }; printf '%s' "$s"; }
notify_waybar() { pkill -RTMIN+$SIG -x waybar 2>/dev/null; }

# Save the current track's art into $RUN and point $RUN/cover at it.
fetch_cover() {
    local url=$1 out="$RUN/cover-$(date +%s%N).img" src
    rm -f "$RUN"/cover-*.img
    case "$url" in
        file://*) src=${url#file://}; cp -f "$(printf '%b' "${src//%/\\x}")" "$out" 2>/dev/null ;;
        http*://*) curl -fsSL --max-time 5 -o "$out" "$url" 2>/dev/null ;;
    esac
    if [[ -s "$out" ]]; then printf '%s' "$out" > "$RUN/cover"; else : > "$RUN/cover"; fi
    notify_waybar
}

pos=0 last="" last_art="" active=0
: > "$RUN/player"; : > "$RUN/cover"
while :; do
    # One playerctl call: pick a Playing player, else a Paused one. The
    # plasma-browser-integration mirror only wins if nothing else exists, but its
    # album art is borrowed when the chosen player has none for the same title.
    line=$(playerctl -a metadata --format $'{{status}}\t{{playerName}}\t{{artist}}\t{{title}}\t{{mpris:artUrl}}' 2>/dev/null |
        awk -F'\t' '
            { n++; st[n] = $1; tt[n] = $4; aa[n] = $5; ln[n] = $0
              rank = ($1=="Playing" ? 0 : $1=="Paused" ? 2 : 9) + ($2 ~ /^plasma-browser-integration/ ? 1 : 0)
              if (rank < 9 && (best == 0 || rank < bestrank)) { best = n; bestrank = rank } }
            END {
              if (!best) exit
              t = tt[best]; a = aa[best]
              # borrow art from another player playing the same track (titles may be
              # shortened, e.g. "Choo Lo" vs "Choo Lo • The Local Train")
              for (i = 1; i <= n && a == ""; i++)
                if (i != best && aa[i] != "" && tt[i] != "" && (index(t, tt[i]) == 1 || index(tt[i], t) == 1)) a = aa[i]
              split(ln[best], f, "\t"); print f[1] "\037" f[2] "\037" f[3] "\037" f[4] "\037" a }')

    if [[ -z "$line" ]]; then
        if (( active )); then
            : > "$RUN/player"; : > "$RUN/cover"; rm -f "$RUN"/cover-*.img
            active=0 last="" last_art="" pos=0
            notify_waybar
        fi
        printf '{"text": "", "class": "stopped"}\n'
        sleep 1
        continue
    fi

    IFS=$'\037' read -r status player artist title art <<< "$line"   # \037: tabs would merge empty fields
    printf '%s' "$player" > "$RUN/player"
    if (( ! active )); then active=1; notify_waybar; fi
    if [[ "$art" != "$last_art" ]]; then last_art=$art; fetch_cover "$art" & fi

    if [[ -n "$artist" && -n "$title" ]]; then full="$artist - $title"; else full="$artist$title"; fi
    # icon is what a click will do: pause while playing, play while paused
    [[ "$status" == "Playing" ]] && icon="⏸" || icon="▶"

    if [[ "$full" != "$last" ]]; then last=$full pos=0; fi

    if (( ${#full} <= WIDTH )); then
        shown=$full
    else
        padded="$full    "
        plen=${#padded}
        shown="${padded:pos}${padded:0:pos}"
        shown=${shown:0:WIDTH}
        [[ "$status" == "Playing" ]] && pos=$(( (pos + 1) % plen ))   # only scroll while playing
    fi

    printf '{"text": "%s %s", "class": "%s", "tooltip": "%s"}\n' \
        "$icon" "$(json_escape "$shown")" "${status,,}" "$(json_escape "$full ($player)")"
    sleep "$TICK"
done
