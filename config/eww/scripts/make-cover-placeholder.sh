#!/usr/bin/env bash
# Draw the "no album art" cover in the current wallpaper colours (re-run by theme.sh):
# a soft diagonal gradient with a music note, saved as ~/.cache/eww/cover-placeholder.png.
# Used by the desktop music card and the waybar pill whenever a cover is missing.
set -e
OUT="$HOME/.cache/eww/cover-placeholder.png"; mkdir -p "${OUT%/*}"
col() { sed -n "s/^\$$1: *\(#[0-9a-fA-F]*\);.*/\1/p" "$HOME/.config/eww/colors.scss"; }
primary=$(col primary); tertiary=$(col tertiary); surface=$(col surface_container)
: "${primary:=#8ccff0}" "${tertiary:=#c7c2ea}" "${surface:=#1b2023}"
NOTE=$'\U000f075a'      # Nerd Font "music" glyph
tmp=$(mktemp --suffix=.png)
FONT=$(fc-match -f %{file} "JetBrainsMono Nerd Font Propo")
magick \
    \( -size 256x256 -define gradient:direction=SouthEast gradient:"$primary"-"$tertiary" \) \
    \( -size 256x256 xc:"$surface" -alpha set -channel A -evaluate set 35% +channel \) -composite \
    \( -size 256x256 radial-gradient:"rgba(255,255,255,0.16)"-"rgba(255,255,255,0)" \) -composite \
    \( -background none -fill "rgba(255,255,255,0.9)" -font "$FONT" -pointsize 130 label:"$NOTE" -trim +repage \) \
    -gravity center -composite \
    "$tmp"
mv -f "$tmp" "$OUT"
