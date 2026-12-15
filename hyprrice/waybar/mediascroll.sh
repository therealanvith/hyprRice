#!/bin/bash
# Waybar media module.
#   mediascroll.sh                       -> status loop (custom/media "exec")
#   mediascroll.sh cover                 -> print album-art path, or nothing (image#cover)
#   mediascroll.sh button <icon>         -> print <icon> only while a player is active (prev/next)
#   mediascroll.sh toggle|next|previous  -> control the player currently shown
#   mediascroll.sh seek 5+|5-            -> seek the shown player
#   mediascroll.sh raise                 -> focus the playing app's window
# The loop sends SIGRTMIN+$SIG to waybar when the cover or visibility changes,
# so the cover and buttons only re-run then instead of polling.
export LC_ALL=C.UTF-8   # count/slice characters, not bytes (system locale is not UTF-8)
WIDTH_PX=220      # titles wider than this (in the bar font) scroll inside exactly this width
WIDTH=32          # fallback without python-gobject: scroll window in characters
HERE=$(dirname "$(readlink -f "$0")")
TICK=0.5          # seconds between updates (scroll speed)
SIG=8             # must match "signal" of image#cover, custom/prev, custom/next
ICON_PLAY="󰐊"     # shown while paused (click = play)
ICON_PAUSE="󰏤"    # shown while playing (click = pause)
PLACEHOLDER=/usr/share/icons/breeze-dark/mimetypes/64/audio-x-generic.svg
RUN="${XDG_RUNTIME_DIR:-/tmp}/waybar-media"
mkdir -p "$RUN"

case "${1:-}" in
    toggle)
        p=$(cat "$RUN/player" 2>/dev/null)
        if [[ -n "$p" ]]; then playerctl -p "$p" play-pause; else playerctl play-pause; fi
        exit ;;
    seek)
        # scroll on the title: seek the shown player (if it can) by $2 seconds, e.g. 5+ / 5-
        p=$(cat "$RUN/player" 2>/dev/null)
        [[ -n "$p" ]] && playerctl -p "$p" position "$2"
        exit ;;
    raise)
        # right-click: focus the window of the app that's playing. The plasma
        # mirror has no window, so try the shown player first, then the others.
        shown=$(cat "$RUN/player" 2>/dev/null)
        for p in $shown $(playerctl -l 2>/dev/null); do
            pid=$(gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus \
                --method org.freedesktop.DBus.GetConnectionUnixProcessID "org.mpris.MediaPlayer2.$p" 2>/dev/null | grep -o '[0-9]\+' | tail -1)
            [[ -n "$pid" ]] || continue
            if hyprctl clients -j | grep -q "\"pid\": $pid,"; then
                hyprctl dispatch "hl.dsp.focus({ window = \"pid:$pid\" })" >/dev/null; exit
            fi
        done
        exit ;;
    next|previous)
        # The shown player may not support skipping (plasma-browser-integration
        # reports CanGoNext=false), so use the first active player that does:
        # the shown one first, then the others (e.g. the browser itself).
        prop=CanGoNext; [[ $1 == previous ]] && prop=CanGoPrevious
        shown=$(cat "$RUN/player" 2>/dev/null)
        for p in $shown $(playerctl -l 2>/dev/null); do
            [[ $(playerctl -p "$p" status 2>/dev/null) == @(Playing|Paused) ]] || continue
            can=$(gdbus call --session --dest "org.mpris.MediaPlayer2.$p" --object-path /org/mpris/MediaPlayer2 \
                --method org.freedesktop.DBus.Properties.Get org.mpris.MediaPlayer2.Player "$prop" 2>/dev/null)
            [[ $can == *true* ]] && { playerctl -p "$p" "$1"; exit; }
        done
        exit ;;
    cover)
        [[ -s "$RUN/player" ]] || exit 0          # nothing playing: hide
        c=$(cat "$RUN/cover" 2>/dev/null)
        if [[ -n "$c" && -s "$c" ]]; then printf '%s\n' "$c"
        elif [[ -f "$PLACEHOLDER" ]]; then printf '%s\n' "$PLACEHOLDER"; fi
        exit 0 ;;
    button)
        [[ -s "$RUN/player" ]] && printf '%s\n' "$2"
        exit 0 ;;
esac

json_escape() { local s=${1//\\/\\\\}; s=${s//\"/\\\"}; s=${s//$'\t'/ }; s=${s//$'\n'/ }; printf '%s' "$s"; }
notify_waybar() { pkill -RTMIN+$SIG -x waybar 2>/dev/null; }
# true when the focused workspace has no windows (the desktop widgets show the song there)
ws_empty() { [[ $(hyprctl activeworkspace -j 2>/dev/null | jq -r '.windows // 1') == 0 ]]; }

# Save the current track's art into $RUN and point $RUN/cover at it.
fetch_cover() {
    local url=$1 out="$RUN/cover-$(date +%s%N).img" src
    case "$url" in
        file://*) src=${url#file://}; cp -f "$(printf '%b' "${src//%/\\x}")" "$out" 2>/dev/null ;;
        http*://*) curl -fsSL --max-time 5 -o "$out" "$url" 2>/dev/null ;;
    esac
    if [[ -s "$out" ]]; then
        printf '%s' "$out" > "$RUN/cover"
        find "$RUN" -name 'cover-*.img' ! -path "$out" -delete
    elif [[ -z "$url" ]]; then
        : > "$RUN/cover"; rm -f "$RUN"/cover-*.img
    fi
    notify_waybar
}

pos=0 last="" last_art="" last_player="" active=0
: > "$RUN/player"; : > "$RUN/cover"
while :; do
    # On an empty workspace the eww now-playing card is visible, so hide the pill
    # (the track is remembered; the cover is re-fetched when it comes back).
    if ws_empty; then
        if (( active )); then
            : > "$RUN/player"; : > "$RUN/cover"; rm -f "$RUN"/cover-*.img
            active=0 last_art=""          # cover is re-fetched when the pill comes back
            notify_waybar
        fi
        printf '{"text": "", "class": "hidden"}\n'
        sleep "$TICK"
        continue
    fi

    # One playerctl call. Best player = Playing over Paused, then the one with the
    # richest metadata (album art, artist). Brave's own MPRIS entry has neither and
    # swaps the song for the tab title when paused; its plasma-browser-integration
    # mirror reports everything, so it wins when present. Art is also borrowed from
    # another player on the same track (titles may be shortened).
    line=$(playerctl -a metadata --format $'{{status}}\t{{playerName}}\t{{artist}}\t{{title}}\t{{mpris:artUrl}}' 2>/dev/null |
        awk -F'\t' '
            $1 == "Playing" || $1 == "Paused" {
              n++; tt[n] = $4; aa[n] = $5; ln[n] = $0
              score = ($1 == "Playing" ? 10 : 0) + ($5 != "" ? 2 : 0) + ($3 != "" ? 1 : 0)
              if (!best || score > bestscore) { best = n; bestscore = score } }
            END {
              if (!best) exit
              t = tt[best]; a = aa[best]
              for (i = 1; i <= n && a == ""; i++)
                if (i != best && aa[i] != "" && tt[i] != "" && (index(t, tt[i]) == 1 || index(tt[i], t) == 1)) a = aa[i]
              split(ln[best], f, "\t"); print f[1] "\037" f[2] "\037" f[3] "\037" f[4] "\037" a }')

    if [[ -z "$line" ]]; then
        if (( active )); then
            : > "$RUN/player"; : > "$RUN/cover"; rm -f "$RUN"/cover-*.img
            active=0 last="" last_art="" last_player="" pos=0
            notify_waybar
        fi
        printf '{"text": "", "class": "stopped"}\n'
        sleep 1
        continue
    fi

    IFS=$'\037' read -r status player artist title art <<< "$line"   # \037: tabs would merge empty fields
    if [[ -n "$artist" && -n "$title" ]]; then full="$artist - $title"; else full="$artist$title"; fi

    # Paused on the same player: keep showing the song we had (some players
    # replace it with junk such as the browser tab title while paused).
    if [[ "$status" == "Paused" && "$player" == "$last_player" && -n "$last" && -z "$artist$art" ]]; then
        full=$last art=$last_art
    fi

    printf '%s' "$player" > "$RUN/player"
    last_player=$player
    if (( ! active )); then active=1; notify_waybar; fi
    if [[ "$art" != "$last_art" ]]; then last_art=$art; fetch_cover "$art" & fi

    [[ "$status" == "Playing" ]] && icon=$ICON_PAUSE || icon=$ICON_PLAY

    if [[ "$full" != "$last" ]]; then
        last=$full pos=0
        # pixel-exact frames (same width every tick); fall back to a fixed
        # character count if python-gobject is missing
        mapfile -t frames < <(python3 -I "$HERE/mediaframes.py" "$full" "$WIDTH_PX" 2>/dev/null)
        if (( ! ${#frames[@]} )); then
            if (( ${#full} <= WIDTH )); then frames=("$full")
            else
                padded="$full    " frames=()
                for (( i = 0; i < ${#padded}; i++ )); do
                    rot="${padded:i}${padded:0:i}"; frames+=("${rot:0:WIDTH}")
                done
            fi
        fi
    fi

    shown=${frames[pos]}
    (( ${#frames[@]} > 1 )) && [[ "$status" == "Playing" ]] && pos=$(( (pos + 1) % ${#frames[@]} ))   # only scroll while playing
    cls="\"${status,,}\""

    printf '{"text": "%s %s", "class": [%s], "tooltip": "%s"}\n' \
        "$icon" "$(json_escape "$shown")" "$cls" "$(json_escape "$full ($player)")"
    sleep "$TICK"
done
