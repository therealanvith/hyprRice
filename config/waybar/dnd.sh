#!/bin/bash

PAUSEFILE="/tmp/dunst-paused"

case "$1" in
    toggle)
        if [ -f "$PAUSEFILE" ]; then
            rm "$PAUSEFILE"
            dunstctl set-paused false
        else
            touch "$PAUSEFILE"
            dunstctl set-paused true
        fi
        ;;
    status)
        if [ -f "$PAUSEFILE" ]; then
            echo '{"text": "󰂛", "class": "dnd-on"}'
        else
            echo '{"text": "󰂚", "class": "dnd-off"}'
        fi
        ;;
esac
