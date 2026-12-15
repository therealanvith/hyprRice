#!/usr/bin/env bash
# Move dock app $1 (dragged) into the slot of app $2 (drop target), save, refresh.
F="$HOME/.config/eww/dock-apps.json"
src="${1#file://}"; src="${src%%$'\n'*}"; src="${src%$'\r'}"
dst="$2"
[ -z "$src" ] || [ "$src" = "$dst" ] && exit 0
new=$(jq -c --arg s "$src" --arg d "$dst" '
  (map(.desktop) | index($s)) as $i |
  (map(.desktop) | index($d)) as $j |
  if $i == null or $j == null then .
  else .[$i] as $item | del(.[$i]) | .[:$j] + [$item] + .[$j:] end' "$F") || exit 1
jq . <<<"$new" > "$F.tmp" && mv "$F.tmp" "$F"
eww update dock_apps="$new" dock_pick=""
