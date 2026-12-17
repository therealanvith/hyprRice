#!/usr/bin/env bash
# panel-ctl.sh net|bt|display|clip ARGS… — run a panel command, refreshing the panel before and after
S="$HOME/.config/eww/scripts"; p="$1"; shift
"$S/$p.py" "$@" &
sleep 0.3; eww update "$p=$("$S/$p.py" status)" >/dev/null 2>&1
wait
eww update "$p=$("$S/$p.py" status)" >/dev/null 2>&1
