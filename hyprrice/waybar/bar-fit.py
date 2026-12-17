#!/usr/bin/env python3
"""Keep the waybar sections from overlapping.

Works out how wide the left (logo + workspaces), centre (music pill) and right
(status icons) sections need to be and picks the fullest layout that fits:

  level 0  everything shown
  level 1  music pill without the song title (cover + prev / play / next)
  level 2  ...and Wi-Fi / Bluetooth show only their icons

The level goes to $XDG_RUNTIME_DIR/waybar-fit; mediascroll.sh and netbt.sh read it.
Section sizes were measured from the live bar (logical px, 13px Noto Sans).
"""
import json, os, signal, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from textwidth import px, MEDIA_FONT

RUN = os.environ.get("XDG_RUNTIME_DIR", "/tmp")
OUT = os.path.join(RUN, "waybar-fit")
MEDIA = os.path.join(RUN, "waybar-media")

BAR_MARGIN = 16          # margin-left + margin-right
SPACING = 4              # "spacing" between the three sections
SAFETY = 12              # keep a little air between sections
HYSTERESIS = 20          # need this much extra room before showing more again
LEFT_BASE, PER_WS = 58, 48            # logo/launcher box + one workspace button
PILL_BASE, TITLE_MAX = 103, 220       # cover + buttons + play icon; title scroll width
RIGHT_BASE = 319                      # right section minus the Wi-Fi and Bluetooth labels


def read(path, default=""):
    try:
        return open(path).read()
    except OSError:
        return default


def hypr(cmd):
    try:
        return json.loads(subprocess.run(["hyprctl", cmd, "-j"], capture_output=True, text=True).stdout)
    except Exception:
        return []


_cache = {}
def width(text, font=None):
    key = (text, font)
    if key not in _cache:
        _cache[key] = px(text, font) if font else px(text)
        if len(_cache) > 200:
            _cache.clear()
    return _cache[key]


def needed(level, n_ws, title, net, bt):
    left = LEFT_BASE + PER_WS * n_ws
    if title is None:
        centre = 0                                   # pill hidden (no player / desktop view)
    elif level >= 1:
        centre = PILL_BASE
    else:
        centre = PILL_BASE + min(TITLE_MAX, width(title, MEDIA_FONT))
    if level >= 2:
        right = RIGHT_BASE + width(net[:1]) + width(bt[:1])
    else:
        right = RIGHT_BASE + width(net) + width(bt)
    return left + centre + right + 2 * SPACING + SAFETY


def signal_waybar():
    subprocess.run(["pkill", "-RTMIN+11", "-x", "waybar"], stderr=subprocess.DEVNULL)
    subprocess.run(["pkill", "-RTMIN+12", "-x", "waybar"], stderr=subprocess.DEVNULL)
    subprocess.run(["pkill", "-USR1", "-f", "waybar/mediascroll.sh$"], stderr=subprocess.DEVNULL)


def main():
    # Event-driven: the eww hypr-events hub (workspaces / desktop view), mediascroll.sh
    # (title / pill shown) and netbt.sh (label text) send USR1 when something changes.
    # Otherwise it sleeps; a 60 s timeout is just a safety net.
    signal.signal(signal.SIGUSR1, lambda *_: None)
    signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGUSR1})
    level = int(read(OUT, "0") or 0)
    avail, checked = None, 0.0
    while True:
        if avail is None or time.monotonic() - checked > 60:
            mons = hypr("monitors")       # screen size: rarely changes, so ask rarely
            mon = next((m for m in mons if m.get("focused")), mons[0] if mons else None)
            avail = (mon["width"] / mon["scale"] if mon else 1280) - BAR_MARGIN
            checked = time.monotonic()
        try:
            n_ws = int(read(os.path.join(RUN, "ws-count"), "0") or 0)
        except ValueError:
            n_ws = 0
        if not n_ws:
            n_ws = sum(1 for w in hypr("workspaces") if w.get("id", 0) > 0)
        title = read(os.path.join(MEDIA, "title")) if read(os.path.join(MEDIA, "player")).strip() else None
        net, bt = read(os.path.join(RUN, "waybar-full-net")), read(os.path.join(RUN, "waybar-full-bt"))

        best = 2
        for lv in (0, 1, 2):
            extra = HYSTERESIS if lv < level else 0      # only show more when clearly roomy
            if needed(lv, n_ws, title, net, bt) + extra <= avail:
                best = lv
                break
        if best != level:
            level = best
            open(OUT, "w").write(str(level))
            signal_waybar()
        signal.sigtimedwait({signal.SIGUSR1}, 60)
        time.sleep(0.05)                                 # coalesce a burst of pokes
        while signal.sigtimedwait({signal.SIGUSR1}, 0):
            pass


if __name__ == "__main__":
    main()
