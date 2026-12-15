#!/bin/bash

STATUS=$(playerctl status 2>/dev/null)

if [ "$STATUS" = "" ] || [ "$STATUS" = "Stopped" ]; then
    echo '{"text": "", "class": "stopped"}'
    exit
fi

ARTIST=$(playerctl metadata artist 2>/dev/null)
TITLE=$(playerctl metadata title 2>/dev/null)
FULL="$ARTIST - $TITLE"
LEN=${#FULL}

if [ "$STATUS" = "Paused" ]; then
    ICON="⏸"
else
    ICON="▶"
fi

if [ $LEN -le 35 ]; then
    echo "{\"text\": \"$ICON $FULL\", \"class\": \"$STATUS\"}"
    exit
fi

PADDED="$FULL    "
PLEN=${#PADDED}
POS=$(( $(date +%s) % $PLEN ))
SCROLLED="${PADDED:$POS}${PADDED:0:$POS}"
DISPLAY="${SCROLLED:0:35}"

echo "{\"text\": \"$ICON $DISPLAY\", \"class\": \"$STATUS\"}"
