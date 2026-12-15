#!/usr/bin/env bash
# {"pct": 12.3, "pos": "0:28", "len": "3:54"} for the now-playing progress bar
playerctl -p plasma-browser-integration,%any metadata \
  --format '{{position}} {{mpris:length}} {{duration(position)}} {{duration(mpris:length)}}' 2>/dev/null |
awk '{ pct = ($2 > 0) ? $1 / $2 * 100 : 0; if (pct > 100) pct = 100
       printf "{\"pct\":%.1f,\"pos\":\"%s\",\"len\":\"%s\"}\n", pct, $3, ($4 == "" ? "0:00" : $4) }'
