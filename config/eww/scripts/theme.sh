#!/usr/bin/env bash
# Recolour the whole setup from a wallpaper (default: the current one).
# usage: theme.sh [path/to/wallpaper]
wp="${1:-$HOME/wallpapers/raw-1.png}"
matugen -c "$HOME/.config/matugen/config.toml" -m dark image "$wp" --prefer saturation -q || exit 1
pkill -SIGUSR2 -x waybar 2>/dev/null          # waybar: reload style
pkill -SIGUSR1 -x kitty 2>/dev/null           # kitty: reload config
dunstctl reload 2>/dev/null                   # dunst: reload config
hyprctl reload >/dev/null 2>&1                # hyprland: border colours
eww reload >/dev/null 2>&1                    # eww widgets
