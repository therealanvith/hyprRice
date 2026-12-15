#!/usr/bin/env python3
"""Print the scroll frames for a media title, one per line.

Every frame is the same pixel width in the bar's font: as many characters as
fit in WIDTH px, topped up with hair spaces (U+200A, ~1px). So the waybar pill
neither wobbles nor needs a fixed-width box with a gap. If the whole title fits,
a single line (the title) is printed and nothing scrolls.

usage: mediaframes.py <title> [width_px] [pango font]
"""
import sys

import gi
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo

title = sys.argv[1]
width = float(sys.argv[2]) if len(sys.argv) > 2 else 220
font = sys.argv[3] if len(sys.argv) > 3 else "SF Pro Display, Inter, sans-serif Medium 12px"

layout = Pango.Layout.new(PangoCairo.FontMap.get_default().create_context())
layout.set_font_description(Pango.FontDescription.from_string(font))


def px(text):
    layout.set_text(text, -1)
    return layout.get_extents()[1].width / Pango.SCALE


if px(title) <= width:
    print(title)
    sys.exit()

HAIR = " "
loop = title + "    "
for pos in range(len(loop)):
    rot = loop[pos:] + loop[:pos]
    lo, hi = 0, len(rot)          # longest prefix that fits
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if px(rot[:mid]) <= width:
            lo = mid
        else:
            hi = mid - 1
    frame = rot[:lo]
    while px(frame + HAIR) <= width:
        frame += HAIR
    print(frame)
