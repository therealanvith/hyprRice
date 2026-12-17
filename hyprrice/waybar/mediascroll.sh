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
PLACEHOLDER="$HOME/.cache/eww/cover-placeholder.png"   # themed, made by eww/scripts/make-cover-placeholder.sh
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
        # waybar's image item ignores an empty answer and keeps drawing the last file,
        # so every picture handed out lives in $RUN as cover-*.img and is deleted when
        # the pill hides (a deleted file is what actually makes the picture go away).
        [[ -s "$RUN/player" ]] || exit 0          # nothing playing: hide
        d=0; read -r d < "${XDG_RUNTIME_DIR:-/tmp}/desktop-empty" 2>/dev/null
        [[ $d == 1 ]] && exit 0                   # desktop view: hidden
        c=$(cat "$RUN/cover" 2>/dev/null)
        if [[ -n "$c" && -s "$c" ]]; then printf '%s\n' "$c"
        elif [[ -s "$PLACEHOLDER" ]]; then
            ph="$RUN/cover-placeholder.img"
            [[ -s "$ph" ]] || cp -f "$PLACEHOLDER" "$ph"
            printf '%s\n' "$ph"
        fi
        exit 0 ;;
    button)
        d=0; read -r d < "${XDG_RUNTIME_DIR:-/tmp}/desktop-empty" 2>/dev/null
        [[ $d == 1 ]] && exit 0
        [[ -s "$RUN/player" ]] && printf '%s\n' "$2"
        exit 0 ;;
esac

json_escape() { local s=${1//\\/\\\\}; s=${s//\"/\\\"}; s=${s//$'\t'/ }; s=${s//$'\n'/ }; printf '%s' "$s"; }
notify_waybar() { pkill -RTMIN+$SIG -x waybar 2>/dev/null; }
# true when the focused workspace has no windows (the desktop widgets show the song there)
# (kept by eww's hypr-events.py hub; a builtin read, so no process per check)
ws_empty() { local d=0; read -r d < "${XDG_RUNTIME_DIR:-/tmp}/desktop-empty" 2>/dev/null; [[ $d == 1 ]]; }

# Save the current track's art into $RUN and point $RUN/cover at it. Runs in the
# background; "want" makes sure a slow download for an earlier song can never land
# after (and over) the current song's cover. Half-downloaded images are rejected.
fetch_cover() {
    local url=$1 out="$RUN/cover-$(date +%s%N).img" src i
    printf '%s' "$url" > "$RUN/want"
    : > "$RUN/cover"; notify_waybar          # new song: show the default until its art arrives
    for i in 1 2 3; do
        case "$url" in
            file://*) src=${url#file://}; cp -f "$(printf '%b' "${src//%/\\x}")" "$out" 2>/dev/null ;;
            http*://*) curl -fsSL --max-time 6 -o "$out" "$url" 2>/dev/null ;;
            *) break ;;
        esac
        e=$(magick "$out" null: 2>&1) && [[ -s "$out" && -z "$e" ]] && break   # full decode, no warnings
        rm -f "$out"; sleep 0.4
    done
    [[ "$(cat "$RUN/want" 2>/dev/null)" == "$url" ]] || { rm -f "$out"; return; }   # a newer song took over
    if [[ -s "$out" ]]; then
        printf '%s' "$out" > "$RUN/cover"
        find "$RUN" -name 'cover-*.img' ! -path "$out" ! -name 'cover-placeholder.img' -delete
    fi
    notify_waybar
}

# ---- main loop -------------------------------------------------------------
# Cheap by design: player metadata is only re-read when media-pick or the
# hypr-events hub sends USR1 (something changed) or every ~10 s as a safety net.
# Between those it just advances the scrolling title, using builtins only.
pos=0 last="" last_art="" last_player="" active=0 vis="" title_out="" line="" since=0
: > "$RUN/player"; : > "$RUN/cover"
dirty=1
trap 'dirty=1' USR1
exec {NAPFD}<> <(:)             # never readable: `read -t` on it is a sleep with no process
# Short waits (scroll ticks) use that process-free read; long idle waits use
# `sleep & wait`, because only `wait` is cut short by USR1 in a script.
nap() {
    if [[ $1 == 0.* ]]; then read -t "$1" -u "$NAPFD" 2>/dev/null
    else sleep "$1" & local sp=$!; wait "$sp"; kill "$sp" 2>/dev/null; fi
}
FIT="${XDG_RUNTIME_DIR:-/tmp}/waybar-fit"      # bar-fit.py: 0 full, 1+ = pill without title
fit=0
jesc() { local s=${1//\\/\\\\}; s=${s//\"/\\\"}; s=${s//$'\t'/ }; JS=${s//$'\n'/ }; }
poke_fit() { pkill -USR1 -f 'waybar/bar-fit.py' 2>/dev/null; }
while :; do
    # On an empty workspace the eww now-playing card is visible, so hide the pill
    # (the track is remembered; the cover is re-fetched when it comes back).
    if ws_empty; then
        if (( active )); then
            : > "$RUN/player"; : > "$RUN/cover"; rm -f "$RUN"/cover-*.img
            active=0 last_art=""          # cover is re-fetched when the pill comes back
        fi
        # always tell the cover/buttons when we switch to hidden, even right after
        # startup (they may still be showing a stale placeholder from before)
        [[ $vis != hidden ]] && { vis=hidden; notify_waybar; poke_fit; }
        printf '{"text": "", "class": "hidden"}\n'
        dirty=1; nap 30; continue       # the hub wakes us when a window shows up
    fi

    if (( dirty || since >= 20 )); then
        dirty=0 since=0
        # One playerctl call. media-pick's choice (playing beats paused, newest to start
        # playing wins) comes first, then Playing over Paused, then the richest metadata.
        # Brave's own MPRIS entry swaps the song for the tab title when paused; its
        # plasma-browser-integration mirror reports everything. Art is also borrowed from
        # another player on the same track (titles may be shortened).
        chosen=""; read -r chosen < "${XDG_RUNTIME_DIR:-/tmp}/media-active" 2>/dev/null
        line=$(playerctl -a metadata --format $'{{status}}\t{{playerInstance}}\t{{artist}}\t{{title}}\t{{mpris:artUrl}}' 2>/dev/null |
            awk -F'\t' -v chosen="$chosen" '
                $1 == "Playing" || $1 == "Paused" {
                  n++; tt[n] = $4; aa[n] = $5; ln[n] = $0
                  score = ($2 == chosen ? 100 : 0) + ($1 == "Playing" ? 10 : 0) + ($5 != "" ? 2 : 0) + ($3 != "" ? 1 : 0)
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
            fi
            frames=() full="" title_out=""; : > "$RUN/title"   # nothing left to redraw
            [[ $vis != stopped ]] && { vis=stopped; notify_waybar; poke_fit; }
            printf '{"text": "", "class": "stopped"}\n'
            # dirty=1: waking from this nap must re-check the players. Without it the
            # loop fell through to the drawing code and flashed the last title again.
            dirty=1; nap 30; continue       # media-pick wakes us when something plays
        fi

        IFS=$'\037' read -r status player artist title art <<< "$line"   # \037: tabs would merge empty fields
        if [[ -n "$artist" && -n "$title" ]]; then full="$artist - $title"; else full="$artist$title"; fi

        # Paused on the same player: keep showing the song we had (some players
        # replace it with junk such as the browser tab title while paused).
        if [[ "$status" == "Paused" && "$player" == "$last_player" && -n "$last" && -z "$artist$art" ]]; then
            full=$last art=$last_art
        fi

        if [[ "$player" != "$last_player" || $vis != shown ]]; then
            printf '%s' "$player" > "$RUN/player"
        fi
        last_player=$player
        active=1
        [[ $vis != shown ]] && { vis=shown; notify_waybar; poke_fit; }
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
        if [[ "$full" != "$title_out" ]]; then
            title_out=$full; printf '%s' "$full" > "$RUN/title"; poke_fit
        fi
        jesc "$full ($player)"; tip=$JS
        cls="\"${status,,}\""
    fi
    (( since++ ))

    fit=0; read -r fit < "$FIT" 2>/dev/null
    if (( fit >= 1 )); then             # bar is crowded: no title
        printf '{"text": "%s", "class": [%s, "compact"], "tooltip": "%s"}\n' "$icon" "$cls" "$tip"
        nap 10; (( since += 19 )); continue
    fi
    shown=${frames[pos]}
    jesc "$shown"
    printf '{"text": "%s %s", "class": [%s], "tooltip": "%s"}\n' "$icon" "$JS" "$cls" "$tip"
    if (( ${#frames[@]} > 1 )) && [[ "$status" == "Playing" ]]; then
        pos=$(( (pos + 1) % ${#frames[@]} ))           # only scroll while playing
        nap "$TICK"
    else
        nap 10; (( since += 19 ))       # static title: nothing to animate, idle until poked
    fi
done
