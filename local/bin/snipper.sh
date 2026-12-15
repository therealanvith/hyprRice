#!/usr/bin/env bash
# Snipping-tool style screenshot:
#   select a region -> copied to the clipboard and saved to ~/Pictures/Screenshots
#   -> a notification pops up; click it to open the image in swappy to draw on it.
DIR="$HOME/Pictures/Screenshots"
mkdir -p "$DIR"
FILE="$DIR/Screenshot_$(date +%Y%m%d_%H%M%S).png"

slurp | grim -g - "$FILE" || { rm -f "$FILE"; exit 1; }   # Esc while selecting = cancel
wl-copy --type image/png < "$FILE"

action=$(notify-send -a Screenshot -i "$FILE" -t 6000 --action=default=Edit --wait \
    "Screenshot copied" "Click to edit · saved in Pictures/Screenshots")
[[ "$action" == "default" ]] && swappy -f "$FILE"
