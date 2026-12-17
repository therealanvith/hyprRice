#!/usr/bin/env bash
# Left-click on dock app $1: open it, or drop the picked-up app into its slot.
pick=$(eww get dock_pick 2>/dev/null)
if [ -n "$pick" ]; then
  eww update dock_pick=""
  "$HOME/.config/eww/scripts/dock-move.sh" "$pick" "$1"
elif [ "$1" != "-sep-" ]; then
  touch "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/app-launch"   # hypr-events.py: focus it if it only goes urgent
  cd "$HOME" && gtk-launch "$1" >/dev/null 2>&1 &   # apps (e.g. kitty) start in ~, not ~/.config/eww
fi
