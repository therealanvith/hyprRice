#!/usr/bin/env bash
# "Good Evening, Anvith  ·  29°C Partly Cloudy  ·  Konchady, Mangaluru" for the Mond clock and lock screen.
#   greet.sh            print (weather refreshed at most every 30 min)
#   greet.sh --update-eww  same as --refresh, and push the result to eww
#   greet.sh --refresh  re-detect the location and weather now (desktop-watch.py runs this
#                       whenever you land on an empty desktop)
NAME="Anvith"
CACHE="$HOME/.cache/eww/weather"; mkdir -p "${CACHE%/*}"

h=$(date +%-H)
if   [ "$h" -lt 5 ];  then g="Good Night"
elif [ "$h" -lt 12 ]; then g="Good Morning"
elif [ "$h" -lt 17 ]; then g="Good Afternoon"
elif [ "$h" -lt 21 ]; then g="Good Evening"
else                       g="Good Night"; fi

# "29°C Partly Cloudy|Yelahanka, Bengaluru" from weather.py (GeoClue location ->
# OpenStreetMap place name -> Open-Meteo weather), cached for 30 minutes
if [ "$1" = --refresh ] || [ "$1" = --update-eww ] || [ ! -s "$CACHE" ] || [ -n "$(find "$CACHE" -mmin +30 2>/dev/null)" ]; then
  w=$(timeout 40 "${0%/*}/weather.py" 2>/dev/null)
  case "$w" in *°*) printf '%s' "$w" > "$CACHE" ;; esac
fi
IFS='|' read -r w city < "$CACHE" 2>/dev/null

out=$(
if [ -n "$w" ] && [ -n "$city" ]; then echo "$g, $NAME  ·  $w  ·  $city"
elif [ -n "$w" ]; then echo "$g, $NAME  ·  $w"
else echo "$g, $NAME"; fi
)
echo "$out"
[ "$1" = --update-eww ] && eww update greet="$out" >/dev/null 2>&1
exit 0
