#!/usr/bin/env python3
"""Keep Auto HDR's boost off real HDR videos (autostarted from hyprland.lua).

Windows-style: Auto HDR never touches real HDR content. The screen shader can't
tell HDR pixels from boosted SDR ones, so this watches the media players (MPRIS,
which Plasma Integration fills in for Brave/YouTube): while a player whose title
says HDR / HDR10 / Dolby Vision / HLG exists (playing or paused), the plain HDR
shader is used (`display.py hdrcontent on`); otherwise the boost is back.
Event-driven: MPRIS PropertiesChanged + players appearing/quitting, no polling.
"""
import os, re, select, subprocess, time

DISPLAY = os.path.expanduser("~/.config/eww/scripts/display.py")
HDR_TITLE = re.compile(r"\b(HDR(10\+?)?|Dolby\s*Vision|HLG)\b", re.I)


def hdr_open():
    out = subprocess.run(["playerctl", "-a", "metadata", "--format", "{{status}}\t{{title}}"],
                         capture_output=True, text=True, timeout=3).stdout
    for line in out.splitlines():
        status, _, title = line.partition("\t")
        if status in ("Playing", "Paused") and HDR_TITLE.search(title):
            return True
    return False


def main():
    mon = subprocess.Popen(["dbus-monitor", "--session",
                            "type='signal',interface='org.freedesktop.DBus.Properties',"
                            "member='PropertiesChanged',path='/org/mpris/MediaPlayer2'",
                            "type='signal',member='NameOwnerChanged',arg0namespace='org.mpris.MediaPlayer2'"],
                           stdout=subprocess.PIPE, bufsize=0)
    current = None
    while True:
        try:
            want = hdr_open()
        except Exception:
            want = current
        if want != current and want is not None:
            current = want
            subprocess.run([DISPLAY, "hdrcontent", "on" if want else "off"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        r, _, _ = select.select([mon.stdout], [], [], 30)
        if r:
            if not os.read(mon.stdout.fileno(), 65536):
                return                                # dbus-monitor died: restart below
            time.sleep(0.2)                           # let a burst of signals land
            while select.select([mon.stdout], [], [], 0)[0]:
                if not os.read(mon.stdout.fileno(), 65536):
                    return


if __name__ == "__main__":
    while True:
        try:
            main()
        except Exception:
            pass
        time.sleep(2)
