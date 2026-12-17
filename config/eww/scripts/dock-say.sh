#!/bin/sh
# Tell dock-auto.py about pointer events: enter | leave | edge
f="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/dock-auto"
[ -p "$f" ] && timeout 1 sh -c 'echo "$1" > "$2"' _ "$1" "$f"
exit 0
