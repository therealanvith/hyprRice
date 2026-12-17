#!/usr/bin/env bash
# run a dolby.py command, then refresh the open panel straight away
d="$HOME/.config/eww/scripts/dolby.py"
"$d" "$@"
eww update dolby="$("$d" status)" >/dev/null 2>&1
