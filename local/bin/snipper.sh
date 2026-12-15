#!/usr/bin/env bash

# 1. Create a temporary file to hold the capture safely
TEMP_FILE=$(mktemp /tmp/screenshot_XXXXXX.png)

# 2. Freeze the screen and select region (Windows Snipping style)
if ! slurp | grim -g - "$TEMP_FILE"; then
    rm -f "$TEMP_FILE"
    exit 1
fi

# 3. Immediately copy it to the clipboard
cat "$TEMP_FILE" | wl-copy --type image/png

# 4. Trigger a "Save As" window using Zenity default location (~/Pictures)
SAVE_PATH=$(zenity --file-selection --save --confirm-overwrite \
    --filename="$HOME/Pictures/Screenshot_$(date +%Y%m%d_%H%M%S).png" \
    --title="Save Screenshot")

# 5. Move the temp file if a location was chosen, otherwise discard safely
if [ -n "$SAVE_PATH" ]; then
    mv "$TEMP_FILE" "$SAVE_PATH"
    notify-send "Screenshot Saved" "Saved to: $SAVE_PATH\n& copied to clipboard!" -i camera
else
    rm -f "$TEMP_FILE"
    notify-send "Screenshot Copied" "Copied to clipboard (Save canceled)" -i camera
fi
