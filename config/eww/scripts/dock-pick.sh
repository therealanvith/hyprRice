#!/usr/bin/env bash
# Right-click on dock app $1: pick it up, or put it back down if already picked.
pick=$(eww get dock_pick 2>/dev/null)
if [ "$pick" = "$1" ]; then eww update dock_pick=""; else eww update dock_pick="$1"; fi
