#!/usr/bin/env python3
"""Bluetooth panel backend (bluetoothctl).

  bt.py status         JSON for the eww panel
  bt.py toggle         adapter power on/off
  bt.py scan           look for new devices for 25 s
  bt.py click MAC      connect / disconnect a paired device, or pair a new one
  bt.py forget MAC     remove a paired device
  bt.py watch          refresh waybar's Bluetooth label on (dis)connect / power changes

Devices are addressed by MAC only, so nearby device names never reach a shell.
"""
import json, os, re, subprocess, sys

RUN = os.environ.get("XDG_RUNTIME_DIR", "/tmp")
BUSY = os.path.join(RUN, "bt-panel-busy")
MAC = re.compile(r"^[0-9A-F]{2}(:[0-9A-F]{2}){5}$")


def sh(*cmd, timeout=10):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except subprocess.TimeoutExpired:
        return ""


def devices(which=None):
    args = ["bluetoothctl", "devices"] + ([which] if which else [])
    out = {}
    for line in sh(*args).splitlines():
        p = line.split(" ", 2)
        if len(p) >= 2 and p[0] == "Device" and MAC.match(p[1]):
            out[p[1]] = p[2] if len(p) > 2 else p[1]
    return out


def info(mac):
    d = {}
    for line in sh("bluetoothctl", "info", mac).splitlines():
        line = line.strip()
        if ": " in line:
            k, v = line.split(": ", 1)
            d.setdefault(k, v)
    return d


ICONS = {"audio-headset": "󰋋", "audio-headphones": "󰋋", "audio-card": "󰓃", "input-keyboard": "󰌌",
         "input-mouse": "󰍽", "input-gaming": "󰊗", "phone": "󰏲", "computer": "󰌢", "input-tablet": "󰓶"}


def status():
    show = sh("bluetoothctl", "show")
    on = "Powered: yes" in show
    scanning = "Discovering: yes" in show
    busy = open(BUSY).read().strip() if os.path.exists(BUSY) else ""
    paired, avail = [], []
    if on:
        pd = devices("Paired")
        for mac, name in pd.items():
            i = info(mac)
            conn = i.get("Connected") == "yes"
            m = re.search(r"\((\d+)\)", i.get("Battery Percentage", ""))
            sub = ("Connecting…" if mac == busy else
                   f"Connected · {m.group(1)}%" if conn and m else
                   "Connected" if conn else "Paired")
            paired.append({"mac": mac, "name": i.get("Alias", name), "connected": conn, "sub": sub,
                           "icon": ICONS.get(i.get("Icon", ""), "󰂯")})
        paired.sort(key=lambda d: (not d["connected"], d["name"].lower()))
        if scanning or busy:
            for mac, name in devices().items():
                if mac in pd or name.replace("-", ":") == mac:
                    continue   # skip already-paired and nameless devices
                avail.append({"mac": mac, "name": name, "connected": False, "sub": "Pairing…" if mac == busy else "Tap to pair",
                              "icon": "󰂯"})
    print(json.dumps({"on": on, "scanning": scanning, "paired": paired, "available": avail[:8],
                      "count": sum(d["connected"] for d in paired)}))


def click(mac):
    if not MAC.match(mac):
        return
    i = info(mac)
    if i.get("Connected") == "yes":
        sh("bluetoothctl", "disconnect", mac)
        return
    open(BUSY, "w").write(mac)
    try:
        if i.get("Paired") != "yes":
            sh("bluetoothctl", "--timeout", "20", "pair", mac, timeout=30)
            sh("bluetoothctl", "trust", mac)
        out = sh("bluetoothctl", "--timeout", "20", "connect", mac, timeout=30)
        if "Connection successful" not in out and info(mac).get("Connected") != "yes":
            name = i.get("Alias", mac)
            sh("notify-send", "-a", "Bluetooth", f"Couldn't connect to {name}",
               "Make sure it's on and in range (or in pairing mode).")
    finally:
        try:
            os.remove(BUSY)
        except OSError:
            pass


def watch():
    """Refresh waybar's Bluetooth label when a device (dis)connects or the adapter
    turns on/off. Signal strength updates during scans are ignored."""
    import select
    mon = subprocess.Popen(["dbus-monitor", "--system",
                            "type='signal',sender='org.bluez',member='PropertiesChanged'",
                            "type='signal',sender='org.bluez',member='InterfacesRemoved'"],
                           stdout=subprocess.PIPE, text=True)
    keys = ('"Connected"', '"Powered"', '"Alias"', '"Paired"', "InterfacesRemoved")
    for line in mon.stdout:
        hit = any(k in line for k in keys)
        while select.select([mon.stdout], [], [], 0.3)[0]:   # read the rest of the burst
            more = mon.stdout.readline()
            if not more:
                break
            hit = hit or any(k in more for k in keys)
        if hit:
            subprocess.run(["pkill", "-RTMIN+12", "-x", "waybar"], stderr=subprocess.DEVNULL)


def main():
    a = sys.argv[1:] or ["status"]
    if a[0] == "status":
        status()
    elif a[0] == "watch":
        watch()
    elif a[0] == "toggle":
        if "Powered: yes" in sh("bluetoothctl", "show"):
            sh("bluetoothctl", "power", "off")
        else:
            sh("rfkill", "unblock", "bluetooth")
            sh("bluetoothctl", "power", "on")
    elif a[0] == "scan":
        subprocess.Popen(["bluetoothctl", "--timeout", "25", "scan", "on"], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif a[0] == "click" and len(a) > 1:
        click(a[1])
    elif a[0] == "forget" and len(a) > 1 and MAC.match(a[1]):
        sh("bluetoothctl", "remove", a[1])


if __name__ == "__main__":
    main()
