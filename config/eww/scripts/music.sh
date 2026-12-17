#!/usr/bin/env bash
# Streams now-playing info as JSON for eww (deflisten). Shows the player chosen by
# ~/.local/bin/media-pick (playing beats paused; newest to start playing wins) and
# switches over as soon as that choice changes.
PICK="${XDG_RUNTIME_DIR:-/tmp}/media-active"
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
PLACEHOLDER="$HOME/.cache/eww/cover-placeholder.png"
[ -s "$PLACEHOLDER" ] || "$HOME/.config/eww/scripts/make-cover-placeholder.sh" 2>/dev/null

# an image is only used once it decodes completely, so the card never shows a
# half-written / half-downloaded cover
whole() { local e; e=$(magick "$1" null: 2>&1) && [ -z "$e" ]; }   # full decode; any warning (e.g. "premature end") = broken

# cover URL -> path of a complete local copy (cached by URL / content), or nothing
fetch_art() {
  local url="$1" f tmp src i
  case "$url" in
    file://*)
      src="${url#file://}"; src=$(printf '%b' "${src//%/\\x}")
      for i in 1 2 3 4; do               # the browser may still be writing it: retry briefly
        if [ -s "$src" ]; then
          tmp=$(mktemp "$ART_DIR/.part.XXXXXX"); cp -f "$src" "$tmp" 2>/dev/null
          if whole "$tmp"; then
            f="$ART_DIR/$(md5sum < "$tmp" | cut -c1-16).img"; mv -f "$tmp" "$f"; echo "$f"; return
          fi
          rm -f "$tmp"
        fi
        sleep 0.4
      done ;;
    http*)
      f="$ART_DIR/$(printf %s "$url" | md5sum | cut -c1-16).img"
      [ -s "$f" ] && { echo "$f"; return; }
      tmp=$(mktemp "$ART_DIR/.part.XXXXXX")
      for i in 1 2; do
        if curl -sfL --max-time 8 -o "$tmp" "$url" && whole "$tmp"; then
          mv -f "$tmp" "$f"; echo "$f"; return
        fi
      done
      rm -f "$tmp" ;;
  esac
}

show() {   # status title artist url -> one JSON line
  local status="$1" title="$2" artist="$3" url="$4" art tint="140,207,240"
  art=$(fetch_art "$url")
  ls -1t "$ART_DIR" 2>/dev/null | grep -v '\.tint$' | tail -n +21 | sed "s|^|$ART_DIR/|" | while read -r old; do rm -f "$old" "$old.tint"; done   # keep last 20 covers
  if [ -n "$art" ]; then tint=$(tint_of "$art"); else art="$PLACEHOLDER"; fi   # no cover: themed default
  jq -cn --arg s "${status:-Stopped}" --arg t "$title" --arg a "$artist" --arg p "$art" --arg c "$tint" \
    '{status:$s, title:$t, artist:$a, art:$p, tint:$c}'
}

pick() { cur=""; read -r cur < "$PICK" 2>/dev/null; }   # builtin read: no process per check
pc=""
trap '[ -n "$pc" ] && kill "$pc" 2>/dev/null; exit' EXIT TERM INT HUP
echo "$empty"
while true; do
  pick; chosen=$cur
  if [ -z "$chosen" ]; then
    echo "$empty"
    while pick; [ -z "$cur" ]; do sleep 1; done
    continue
  fi
  # follow the chosen player; a coprocess so we know playerctl's PID and can stop it
  coproc PC { exec playerctl -p "$chosen" --follow metadata \
      --format $'{{status}}\037{{title}}\037{{artist}}\037{{mpris:artUrl}}' 2>/dev/null; }
  pc=$PC_PID; exec {fd}<&"${PC[0]}"
  while :; do
    if IFS=$'\037' read -t 0.2 -r status title artist url <&"$fd"; then   # \037: tabs would merge empty fields
      show "$status" "$title" "$artist" "$url"
    elif [ $? -le 128 ]; then
      sleep 1; break                                 # player went away
    fi
    pick; [ "$cur" = "$chosen" ] || break                    # a different player took over
  done
  kill "$pc" 2>/dev/null; wait "$pc" 2>/dev/null; exec {fd}<&-; pc=""
done
