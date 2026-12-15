#!/usr/bin/env bash
# "Good Evening, Anvith  ·  29°C Partly Cloudy" for the Mond clock and lock screen.
NAME="Anvith"
CITY=""            # leave empty to detect from your IP, or set e.g. CITY="Mangalore"
CACHE="$HOME/.cache/eww/weather"; mkdir -p "${CACHE%/*}"

h=$(date +%-H)
if   [ "$h" -lt 5 ];  then g="Good Night"
elif [ "$h" -lt 12 ]; then g="Good Morning"
elif [ "$h" -lt 17 ]; then g="Good Afternoon"
elif [ "$h" -lt 21 ]; then g="Good Evening"
else                       g="Good Night"; fi

# refresh weather at most every 30 min
if [ ! -s "$CACHE" ] || [ -n "$(find "$CACHE" -mmin +30 2>/dev/null)" ]; then
  w=$(curl -sf --max-time 6 "https://wttr.in/${CITY// /+}?format=%t+%C" 2>/dev/null)
  case "$w" in *°*) printf '%s' "$w" > "$CACHE" ;; esac
fi
# "29°C Partly Cloudy": drop the +, capitalise each word and the C/F unit
w=$(tr -d '+' < "$CACHE" 2>/dev/null | sed 's/ *$//; s/\b\(.\)/\u\1/g; s/°c/°C/; s/°f/°F/')

if [ -n "$w" ]; then echo "$g, $NAME  ·  $w"; else echo "$g, $NAME"; fi
