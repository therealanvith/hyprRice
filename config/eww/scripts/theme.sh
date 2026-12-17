#!/usr/bin/env bash
# Recolour the whole setup from a wallpaper (default: the current one).
# usage: theme.sh [path/to/wallpaper]
wp="${1:-$HOME/wallpapers/raw-1.png}"
matugen -c "$HOME/.config/matugen/config.toml" -m dark image "$wp" --prefer saturation -q || exit 1
# login screen (SDDM 'mond' theme) background: blurred + dimmed wallpaper, like hyprlock
[ -w /usr/local/share/sddm-mond ] && magick "$wp" -resize 1920x1200^ -gravity center -extent 1920x1200 \
  -blur 0x18 -modulate 72,110 /usr/local/share/sddm-mond/bg.png
pkill -SIGUSR2 -x waybar 2>/dev/null          # waybar: reload style
pkill -SIGUSR1 -x kitty 2>/dev/null           # kitty: reload config
dunstctl reload 2>/dev/null                   # dunst: reload config
hyprctl reload >/dev/null 2>&1                # hyprland: border colours
~/.config/eww/scripts/make-cover-placeholder.sh  # "no album art" cover in the new colours
# eww widgets: full restart, not `eww reload` (0.5 leaves the old layer surfaces
# behind on reload, stacking duplicate clocks and invisible click-catchers)
~/.config/eww/launch.sh >/dev/null 2>&1
