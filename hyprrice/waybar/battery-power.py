#!/usr/bin/env python3
"""Battery + power mode in one waybar item (custom/battpower).

Runs for the whole session and prints a JSON line whenever the battery or the
power profile changes (UPower and power-profiles-daemon D-Bus signals, no polling).
  battery-power.py            the waybar stream
  battery-power.py cycle      next power mode (saver -> balanced -> performance)
"""
import json, subprocess, sys

MODES = ["power-saver", "balanced", "performance"]
MODE_ICON = {"power-saver": "󰌪", "balanced": "󰗑", "performance": "󰓅"}
MODE_NAME = {"power-saver": "Power saver", "balanced": "Balanced", "performance": "Performance"}

if len(sys.argv) > 1 and sys.argv[1] == "cycle":
    cur = subprocess.run(["powerprofilesctl", "get"], capture_output=True, text=True).stdout.strip()
    nxt = MODES[(MODES.index(cur) + 1) % len(MODES)] if cur in MODES else "balanced"
    subprocess.run(["powerprofilesctl", "set", nxt])
    sys.exit()

from gi.repository import Gio, GLib

bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
UP, UP_DEV = "org.freedesktop.UPower", "/org/freedesktop/UPower/devices/DisplayDevice"
PP_NAMES = [("net.hadess.PowerProfiles", "/net/hadess/PowerProfiles"),
            ("org.freedesktop.UPower.PowerProfiles", "/org/freedesktop/UPower/PowerProfiles")]


def prop(name, path, iface, key):
    try:
        return bus.call_sync(name, path, "org.freedesktop.DBus.Properties", "Get",
                             GLib.Variant("(ss)", (iface, key)), GLib.VariantType("(v)"),
                             0, 2000, None).unpack()[0]
    except Exception:
        return None


def profile():
    for name, path in PP_NAMES:
        p = prop(name, path, name, "ActiveProfile")
        if p:
            return p
    return "balanced"


def hm(secs):
    h, m = divmod(int(secs) // 60, 60)
    return f"{h} h {m} min" if h else f"{m} min"


last = None
def emit(*_):
    global last
    pct = round(prop(UP, UP_DEV, UP + ".Device", "Percentage") or 0)
    state = prop(UP, UP_DEV, UP + ".Device", "State") or 0          # 1 charging, 2 discharging, 4 full
    mode = profile()
    charging = state in (1, 4)
    text = f"{MODE_ICON.get(mode, '󰗑')} {'󱐋' if state == 1 else ''}{pct}%"
    cls = [mode, "charging" if state == 1 else ""]
    if not charging:
        cls.append("critical" if pct <= 10 else "warning" if pct <= 20 else "")
    lines = [f"{MODE_NAME.get(mode, mode)} mode", f"Battery {pct}%"]
    if state == 1:
        t = prop(UP, UP_DEV, UP + ".Device", "TimeToFull") or 0
        lines[1] += f" · charging" + (f", full in {hm(t)}" if t else "")
    elif state == 4:
        lines[1] += " · full"
    else:
        t = prop(UP, UP_DEV, UP + ".Device", "TimeToEmpty") or 0
        if t:
            lines[1] += f" · about {hm(t)} left"
    lines.append("Click to change power mode")
    out = json.dumps({"text": text, "class": [c for c in cls if c], "percentage": pct,
                      "tooltip": "\n".join(lines)})
    if out != last:
        last = out
        print(out, flush=True)


bus.signal_subscribe(UP, "org.freedesktop.DBus.Properties", "PropertiesChanged", UP_DEV, None, 0, emit)
for name, path in PP_NAMES:
    bus.signal_subscribe(name, "org.freedesktop.DBus.Properties", "PropertiesChanged", path, None, 0, emit)
GLib.timeout_add_seconds(60, lambda: (emit(), True)[1])   # "time left" drifts without a signal
emit()
GLib.MainLoop().run()
