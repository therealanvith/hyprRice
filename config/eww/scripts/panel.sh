#!/usr/bin/env bash
# panel.sh dolby|net|bt|display|close — open one popup panel (closing any other) with a
# clear full-screen backdrop behind it that closes it when you click outside.
S="$HOME/.config/eww/scripts"
PANELS="dolby net bt display clip"
pgrep -x eww >/dev/null || { ~/.config/eww/launch.sh; sleep 0.5; }
open=$(eww active-windows 2>/dev/null | cut -d: -f1)

close_all() {
    for p in $PANELS panel-backdrop; do
        grep -qx "$p" <<<"$open" && eww close "$p" >/dev/null 2>&1
    done
    for p in $PANELS; do eww update "${p}_open=false"; done
}

want="$1"
if [ "$want" = close ] || grep -qx "$want" <<<"$open"; then
    close_all
    exit 0
fi
close_all
case "$want" in
    dolby) eww update dolby="$("$S/dolby.py" status)" ;;
    net)   eww update net="$("$S/net.py" status)"; (setsid "$S/net.py" rescan >/dev/null 2>&1 &) ;;
    bt)    eww update bt="$("$S/bt.py" status)" ;;
    display) eww update display="$("$S/display.py" status)" ;;
    clip)    eww update clip="$("$S/clip.py" status)" ;;
    *) exit 1 ;;
esac
eww update "${want}_open=true"
eww open panel-backdrop
eww open "$want"
