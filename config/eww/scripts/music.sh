#!/usr/bin/env bash
# Streams now-playing info as JSON for eww (deflisten). Prefers the browser-integration
# player (has real title/artist/art for the Spotify web app), then any other player.
PLAYERS="plasma-browser-integration,%any"
ART_DIR="$HOME/.cache/eww/art"; mkdir -p "$ART_DIR"
empty='{"status":"Stopped","title":"","artist":"","art":"","tint":"140,207,240"}'

# most vivid of the cover's 6 main colours (falls back to the theme blue), cached per cover
tint_of() {
  local f="$1" c="$1.tint"
  [ -s "$c" ] || magick "$f" -resize 64x64 -colors 6 -unique-colors txt: 2>/dev/null |
    sed -n 's/^[^(]*(\([0-9.]*\),\([0-9.]*\),\([0-9.]*\).*/\1 \2 \3/p' |
    awk '{ r=int($1); g=int($2); b=int($3); mx=r; if(g>mx)mx=g; if(b>mx)mx=b; mn=r; if(g<mn)mn=g; if(b<mn)mn=b
           v=mx/255; s=(mx>0)?(mx-mn)/mx:0; score=s*(v>0.25?v:0)
           if(score>best){best=score; out=r","g","b} } END { print ((out && best >= 0.2) ? out : "140,207,240") }' > "$c"
  cat "$c" 2>/dev/null || echo "140,207,240"
}
echo "$empty"
while true; do
  playerctl -p "$PLAYERS" --follow metadata \
    --format $'{{status}}\t{{title}}\t{{artist}}\t{{mpris:artUrl}}' 2>/dev/null |
  while IFS=$'\t' read -r status title artist url; do
    art=""
    case "$url" in
      file://*) src="${url#file://}"
                if [ -f "$src" ]; then art="$ART_DIR/$(md5sum < "$src" | cut -c1-16).${src##*.}"
                  [ -s "$art" ] || cp -f "$src" "$art"; fi ;;
      http*)    f="$ART_DIR/$(printf %s "$url" | md5sum | cut -c1-16).img"
                [ -s "$f" ] || curl -sfL --max-time 5 -o "$f" "$url"
                [ -s "$f" ] && art="$f" ;;
    esac
    ls -1t "$ART_DIR" 2>/dev/null | grep -v '\.tint$' | tail -n +21 | sed "s|^|$ART_DIR/|" | while read -r old; do rm -f "$old" "$old.tint"; done   # keep last 20 covers
    tint="140,207,240"; [ -n "$art" ] && tint=$(tint_of "$art")
    jq -cn --arg s "${status:-Stopped}" --arg t "$title" --arg a "$artist" --arg p "$art" --arg c "$tint" \
      '{status:$s, title:$t, artist:$a, art:$p, tint:$c}'
  done
  echo "$empty"; sleep 2          # no player: wait and retry
done
