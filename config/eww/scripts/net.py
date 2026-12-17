#!/usr/bin/env python3
"""Wi-Fi panel backend (NetworkManager).

  net.py status        JSON for the eww panel
  net.py toggle        Wi-Fi radio on/off
  net.py rescan        scan for networks
  net.py connect HEX   connect / disconnect the network whose SSID is HEX-encoded
  net.py wired DEV     connect / disconnect a wired (LAN) device
  net.py watch         notify (with a Sign in button) when a captive portal appears
  net.py signin        open the captive-portal sign-in page (hotel/college/Sophos etc.)

SSIDs are hex-encoded in the UI so a hostile network name can never reach a shell.
"""
import json, os, re, subprocess, sys

RUN = os.environ.get("XDG_RUNTIME_DIR", "/tmp")
BUSY = os.path.join(RUN, "net-panel-busy")
IFACE = "wlan0"
CHECK_URI = "http://ping.archlinux.org/nm-check.txt"   # NetworkManager's own check URL


def sh(*cmd, timeout=15):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except subprocess.TimeoutExpired:
        return ""


def split(line):
    """nmcli -t splits on ':' and escapes literal ones as '\\:'."""
    out, cur, esc = [], "", False
    for ch in line:
        if esc:
            cur += ch; esc = False
        elif ch == "\\":
            esc = True
        elif ch == ":":
            out.append(cur); cur = ""
        else:
            cur += ch
    out.append(cur)
    return out


def known():
    """SSID -> connection name for saved Wi-Fi profiles."""
    res = {}
    for line in sh("nmcli", "-t", "-f", "NAME,TYPE", "con", "show").splitlines():
        f = split(line)
        if len(f) >= 2 and f[1] == "802-11-wireless":
            ssid = sh("nmcli", "-g", "802-11-wireless.ssid", "con", "show", f[0]) or f[0]
            res[ssid] = f[0]
    return res


def bars(sig):
    return "󰤨" if sig >= 75 else "󰤥" if sig >= 50 else "󰤢" if sig >= 25 else "󰤟"


def status():
    on = sh("nmcli", "radio", "wifi") == "enabled"
    saved = known()
    nets = {}
    if on:
        for line in sh("nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "dev", "wifi", "list",
                       "--rescan", "no").splitlines():
            f = split(line)
            if len(f) < 4 or not f[1]:
                continue
            inuse, ssid, sig, sec = f[0] == "*", f[1], int(f[2] or 0), f[3]
            n = nets.get(ssid)
            if n is None or sig > n["signal"] or inuse:
                nets[ssid] = {"signal": sig, "secure": bool(sec and sec != "--"),
                              "active": inuse or (n or {}).get("active", False)}
    try:
        busy = bytes.fromhex(open(BUSY).read().strip()).decode()
    except Exception:
        busy = ""
    lst = []
    for ssid, n in sorted(nets.items(), key=lambda kv: (not kv[1]["active"], kv[0] not in saved, -kv[1]["signal"])):
        sub = "Connected" if n["active"] else "Connecting…" if ssid == busy else \
              "Saved" if ssid in saved else "Secured" if n["secure"] else "Open"
        lst.append({"id": ssid.encode().hex(), "ssid": ssid, "icon": bars(n["signal"]),
                    "lock": "󰌾" if n["secure"] else "", "sub": sub, "active": n["active"]})
    cur = next((x for x in lst if x["active"]), None)
    ip = sh("nmcli", "-g", "IP4.ADDRESS", "dev", "show", IFACE).split("/")[0] if cur else ""
    conn = sh("nmcli", "networking", "connectivity")          # full / portal / limited / none
    if conn == "portal" and cur:
        cur["sub"] = "Sign-in required"
    print(json.dumps({"on": on, "ssid": cur["ssid"] if cur else "", "ip": ip,
                      "networks": lst[:9], "busy": bool(busy), "wired": wired(),
                      "portal": conn == "portal", "limited": conn == "limited"}))


def wired():
    out = []
    for line in sh("nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "dev").splitlines():
        f = split(line)
        if len(f) < 4 or f[1] != "ethernet":
            continue
        dev, state, con = f[0], f[2], f[3]
        up = state.startswith("connected")
        sub = ("Connected" if up else "Connecting…" if "connecting" in state else
               "Cable unplugged" if state == "unavailable" else "Disconnected")
        ip = sh("nmcli", "-g", "IP4.ADDRESS", "dev", "show", dev).split("/")[0] if up else ""
        out.append({"dev": dev, "name": con if up and con else "Ethernet", "active": up,
                    "sub": f"{sub} · {ip}" if ip else sub, "plugged": state != "unavailable"})
    return out


def portal_url():
    """Where the captive portal redirects to; falls back to a plain-HTTP page that triggers it."""
    try:
        r = subprocess.run(["curl", "-s", "-m", "5", "-o", "/dev/null", "-w", "%{redirect_url}", CHECK_URI],
                           capture_output=True, text=True, timeout=8).stdout.strip()
    except Exception:
        r = ""
    return r if r.startswith(("http://", "https://")) else "http://neverssl.com"


def ask_password_and_connect(ssid, cmd):
    """Panel-style password prompt (prompt.py) that stays open on a wrong
    password. Returns the last nmcli result, or None if cancelled."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import prompt
    r = None
    sh(os.path.join(os.path.dirname(os.path.abspath(__file__)), "panel.sh"), "close")
    with prompt.Prompt("Wi-Fi password", f"Enter the password for “{ssid}”", password=True) as p:
        while True:
            kind, pw = p.wait()
            if kind != "answer":
                return None
            if len(pw) < 8:
                p.update(error="Wi-Fi passwords are at least 8 characters")
                continue
            p.update(busy=f"Connecting to {ssid}…", error="")
            r = subprocess.run(cmd + ["password", pw], capture_output=True, text=True, timeout=45)
            if r.returncode == 0:
                return r
            sh("nmcli", "con", "delete", "id", ssid)       # drop the half-made profile
            out = (r.stderr + r.stdout).lower()
            wrong = "secrets were required" in out or "password" in out
            if not wrong:
                return r
            p.update(busy="", error="Wrong password, try again")


def connect(hexid):
    ssid = bytes.fromhex(hexid).decode()
    active = [split(l) for l in sh("nmcli", "-t", "-f", "NAME,TYPE,DEVICE", "con", "show", "--active").splitlines()]
    saved = known()
    name = saved.get(ssid)
    if name and any(a[0] == name for a in active):
        sh("nmcli", "con", "down", "id", name)
        return
    open(BUSY, "w").write(hexid)
    try:
        if name:
            r = subprocess.run(["nmcli", "con", "up", "id", name], capture_output=True, text=True, timeout=45)
        else:
            sec = ""
            for line in sh("nmcli", "-t", "-f", "SSID,SECURITY", "dev", "wifi", "list", "--rescan", "no").splitlines():
                f = split(line)
                if f[0] == ssid:
                    sec = f[1]; break
            cmd = ["nmcli", "dev", "wifi", "connect", ssid, "ifname", IFACE]
            if sec and sec != "--":
                r = ask_password_and_connect(ssid, cmd)
                if r is None:          # cancelled
                    return
            else:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
        if r.returncode != 0:
            msg = (r.stderr or r.stdout).strip().splitlines()[-1:] or ["failed"]
            sh("notify-send", "-a", "Wi-Fi", f"Couldn't connect to {ssid}", msg[0])
            if not name:   # don't keep a broken profile from a wrong password
                sh("nmcli", "con", "delete", "id", ssid)
    finally:
        try:
            os.remove(BUSY)
        except OSError:
            pass


def watch():
    """Refresh the waybar Wi-Fi label on network changes, and pop a notification
    with a Sign in button when a network wants a login."""
    import select, time
    p = subprocess.Popen(["nmcli", "monitor"], stdout=subprocess.PIPE, text=True)
    for line in p.stdout:
        # any network change: refresh waybar's Wi-Fi label (one poke per burst of events)
        while select.select([p.stdout], [], [], 0.3)[0]:
            more = p.stdout.readline()
            if not more:
                break
            line += more
        try:                       # make netbt.sh re-ask NetworkManager (it caches the name)
            os.remove(os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "waybar-net-cache"))
        except OSError:
            pass
        subprocess.run(["pkill", "-RTMIN+11", "-x", "waybar"], stderr=subprocess.DEVNULL)
        if "Connectivity is now 'portal'" in line:
            ssid = ""
            for l in sh("nmcli", "-t", "-f", "ACTIVE,SSID", "dev", "wifi").splitlines():
                f = split(l)
                if f[0] == "yes":
                    ssid = f[1]
            subprocess.Popen(["sh", "-c", '[ "$(notify-send -a Network -i network-wireless -A signin="Sign in" '
                              '"Sign-in required" "$1 wants you to log in before you can use the internet.")" = signin ] '
                              '&& "$0" signin', os.path.abspath(__file__), ssid or "This network"],
                             start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    a = sys.argv[1:] or ["status"]
    if a[0] == "status":
        status()
    elif a[0] == "toggle":
        on = sh("nmcli", "radio", "wifi") == "enabled"
        sh("nmcli", "radio", "wifi", "off" if on else "on")
    elif a[0] == "rescan":
        sh("nmcli", "networking", "connectivity", "check", timeout=15)
        sh("nmcli", "dev", "wifi", "rescan", timeout=20)
    elif a[0] == "wired" and len(a) > 1 and re.fullmatch(r"[A-Za-z0-9_.-]+", a[1]):
        state = sh("nmcli", "-g", "GENERAL.STATE", "dev", "show", a[1])
        sh("nmcli", "dev", "disconnect" if state.startswith("100") else "connect", a[1], timeout=45)
    elif a[0] == "watch":
        watch()
    elif a[0] == "signin":
        subprocess.Popen(["xdg-open", portal_url()], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif a[0] == "connect" and len(a) > 1 and all(c in "0123456789abcdef" for c in a[1]):
        connect(a[1])


if __name__ == "__main__":
    main()
