#!/usr/bin/env bash
# Waybar Wi-Fi / Bluetooth items that can drop their names when the bar is crowded.
#   netbt.sh net | netbt.sh bt   -> one JSON line for custom/net or custom/bt
# bar-fit.py sets $XDG_RUNTIME_DIR/waybar-fit; at level 2+ only the icon is shown.
# The full text is also written to $XDG_RUNTIME_DIR/waybar-full-<net|bt> so
# bar-fit.py can tell how much room the names would need.
RUN="${XDG_RUNTIME_DIR:-/tmp}"
I_WIFI=$'\uf1eb' I_ETH=$'\U000f0200' I_BT=$'\uf293'   # Nerd Font icons
level=$(cat "$RUN/waybar-fit" 2>/dev/null || echo 0)
esc() { local s=${1//\\/\\\\}; s=${s//\"/\\\"}; s=${s//$'\n'/\\n}; printf '%s' "$s"; }

emit() {   # kind icon name class tooltip
    local full="$2${3:+ $3}" text="$2${3:+ $3}"
    local old=""; read -r old < "$RUN/waybar-full-$1" 2>/dev/null
    if [[ "$full" != "$old" ]]; then           # label changed: let bar-fit re-check the room
        printf '%s' "$full" > "$RUN/waybar-full-$1"
        pkill -USR1 -f 'waybar/bar-fit.py' 2>/dev/null
    fi
    (( level >= 2 )) && text="$2"
    printf '{"text": "%s", "class": "%s", "tooltip": "%s"}\n' "$(esc "$text")" "$4" "$(esc "$5")"
}

# Download / upload speed for the tooltip, from the kernel's byte counters
# (builtins only: this runs every 2 s). Speed is measured against the previous run.
speed() {   # iface -> sets SPEED
    local d=/sys/class/net/$1/statistics rx tx now prx ptx pt
    read -r rx < "$d/rx_bytes" 2>/dev/null || { SPEED=""; return; }
    read -r tx < "$d/tx_bytes"
    now=${EPOCHREALTIME/./}; now=${now:0:13}                      # ms
    { read -r prx ptx pt < "$RUN/waybar-net-bytes"; } 2>/dev/null
    printf '%s %s %s\n' "$rx" "$tx" "$now" > "$RUN/waybar-net-bytes"
    if [[ -n "$pt" ]] && (( now > pt )); then
        SPEED="↓ $(rate $(( (rx - prx) * 1000 / (now - pt) )))   ↑ $(rate $(( (tx - ptx) * 1000 / (now - pt) )))"
    else
        SPEED="measuring speed…"
    fi
}
rate() {    # bytes/s -> human
    local b=$1
    (( b < 0 )) && b=0
    if   (( b >= 1048576 )); then printf '%d.%d MB/s' $(( b / 1048576 )) $(( b * 10 / 1048576 % 10 ))
    elif (( b >= 1024 ));    then printf '%d KB/s' $(( b / 1024 ))
    else printf '%d B/s' "$b"; fi
}

case "$1" in
net)
    # NetworkManager is only asked when the cache is gone (net.py watch deletes it on
    # any network change) or older than 30 s; the tooltip speed updates every run.
    CACHE="$RUN/waybar-net-cache" now_s=${EPOCHSECONDS}
    kind="" icon="" name="" class="" tip="" iface="" ts=0
    [[ -s "$CACHE" ]] && IFS=$'\x1f' read -r ts kind icon name class tip iface < "$CACHE"
    if (( now_s - ts > 30 )) || [[ -z "$kind" ]]; then
        iface=$(ip route show default 2>/dev/null | awk '{for(i=1;i<NF;i++) if($i=="dev"){print $(i+1); exit}}')
        if nmcli -t -f TYPE,STATE dev 2>/dev/null | grep -q '^ethernet:connected'; then
            kind=net icon="$I_ETH" name="Ethernet" class=ethernet tip="Wired connection"
        elif [ "$(nmcli radio wifi 2>/dev/null)" != enabled ]; then
            kind=net icon="󰖪" name="" class=disconnected tip="Wi-Fi is off (click to turn on)"
        else
            line=$(nmcli -t -f ACTIVE,SIGNAL,SSID dev wifi list --rescan no 2>/dev/null | grep -m1 '^yes:')
            if [ -n "$line" ]; then
                sig=$(cut -d: -f2 <<<"$line"); ssid=$(cut -d: -f3- <<<"$line" | sed 's/\\:/:/g')
                kind=net icon="$I_WIFI" name="$ssid" class=wifi tip="$ssid  ·  ${sig}%"
            else
                kind=net icon="󰖪" name="Disconnected" class=disconnected tip="Wi-Fi on, not connected"
            fi
        fi
        printf '%s\x1f%s\x1f%s\x1f%s\x1f%s\x1f%s\x1f%s\n' "$now_s" "$kind" "$icon" "$name" "$class" "$tip" "$iface" > "$CACHE"
    fi
    if [[ -n "$iface" && $class != disconnected ]]; then
        speed "$iface"; [[ -n "$SPEED" ]] && tip="$tip"$'\n'"$SPEED"
    fi
    emit net "$icon" "$name" "$class" "$tip" ;;
bt)
    if ! bluetoothctl show 2>/dev/null | grep -q 'Powered: yes'; then
        emit bt "󰂲" "" off "Bluetooth is off"
    else
        mapfile -t names < <(bluetoothctl devices Connected 2>/dev/null | cut -d' ' -f3-)
        case ${#names[@]} in
            0) emit bt "󰂯" "" on "Bluetooth on, nothing connected" ;;
            1) emit bt "$I_BT" "${names[0]}" connected "${names[0]}" ;;
            *) emit bt "$I_BT" "${names[0]} +$(( ${#names[@]} - 1 ))" connected "$(printf '%s\n' "${names[@]}")" ;;
        esac
    fi ;;
esac
