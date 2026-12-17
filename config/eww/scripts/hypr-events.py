#!/usr/bin/env python3
"""One event-driven hub for everything that cares about windows/workspaces.

Run by eww as `(deflisten hypr ...)`; prints {"running": "...", "desktop": bool}
whenever that changes. Talks to Hyprland's sockets directly (no hyprctl/jq
processes) and only does work when Hyprland reports a relevant event.

Also keeps, for the shell scripts:
  $XDG_RUNTIME_DIR/desktop-empty   "1" while an empty workspace is shown
  $XDG_RUNTIME_DIR/ws-count        number of workspaces (for waybar's bar-fit.py)
and pokes the waybar pill / bar-fit when those change, and refreshes the
weather + location greeting when the desktop comes into view (max once a minute).
"""
import glob, json, os, select, signal, socket, subprocess, sys, threading, time

RUN = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
GREET = os.path.expanduser("~/.config/eww/scripts/greet.sh")
TRIGGERS = (b"openwindow>>", b"closewindow>>", b"movewindow", b"workspace", b"createworkspace",
            b"destroyworkspace", b"focusedmon>>", b"activespecial>>", b"monitoradded", b"monitorremoved")
signal.signal(signal.SIGPIPE, signal.SIG_DFL)   # eww closed us: just exit


def hypr_dir():
    sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    if sig:
        return os.path.join(RUN, "hypr", sig)
    dirs = sorted(glob.glob(os.path.join(RUN, "hypr", "*/")), key=os.path.getmtime)
    return dirs[-1].rstrip("/") if dirs else None


def ask(cmd):
    """hyprctl without the process: send 'j/<cmd>' on the request socket."""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(2)
    s.connect(os.path.join(hypr_dir(), ".socket.sock"))
    s.sendall(f"j/{cmd}".encode())
    out = b""
    while chunk := s.recv(65536):
        out += chunk
    s.close()
    return json.loads(out or b"null")


def write(name, value):
    path = os.path.join(RUN, name)
    try:
        if open(path).read() == value:
            return False
    except OSError:
        pass
    with open(path + ".tmp", "w") as f:
        f.write(value)
    os.replace(path + ".tmp", path)
    return True


def poke(pattern, sig):
    subprocess.run(["pkill", f"-{sig}", "-f", pattern], stderr=subprocess.DEVNULL)


last_weather = 0.0
def weather():
    global last_weather
    if time.monotonic() - last_weather < 60:
        return
    last_weather = time.monotonic()
    def run():
        text = subprocess.run([GREET, "--refresh"], capture_output=True, text=True).stdout.strip()
        if text:
            subprocess.run(["eww", "update", f"greet={text}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    threading.Thread(target=run, daemon=True).start()


state = None
def update():
    global state
    try:
        clients = ask("clients") or []
        active = ask("activeworkspace") or {}
        wss = ask("workspaces") or []
    except Exception:
        return
    running = " ".join(sorted({(c.get("class") or "").lower() for c in clients if c.get("class")}))
    desktop = active.get("windows", 1) == 0
    new = {"running": running, "desktop": desktop}
    if new != state:
        state = new
        print(json.dumps(new), flush=True)
    changed_desk = write("desktop-empty", "1" if desktop else "0")
    changed_ws = write("ws-count", str(sum(1 for w in wss if w.get("id", 0) > 0)))
    if changed_desk:
        poke("waybar/mediascroll.sh$", "USR1")
        if desktop:
            weather()
    if changed_desk or changed_ws:
        poke("waybar/bar-fit.py", "USR1")


WIDGETS = ("mond", "dock", "music", "stats")
HEAL_EVENTS = (b"monitoradded", b"monitorremoved", b"configreloaded")
healing = threading.Lock()
def heal():
    """Re-open desktop widgets whose layer surface vanished. A monitor
    reconfigure (HDR / colour mode, 10-bit switch, reload) can drop a surface
    while eww still lists the window as open, so the Mond clock disappears."""
    if not healing.acquire(blocking=False):
        return
    def run():
        try:
            time.sleep(1.5)              # let the output settle first
            try:
                out = subprocess.run(["hyprctl", "layers", "-j"], capture_output=True, text=True, timeout=3).stdout
                have = {l["namespace"] for mon in json.loads(out).values()
                        for lvl in mon["levels"].values() for l in lvl}
            except Exception:
                return
            try:   # the dock is auto-hidden by dock-auto.py: heal whichever one should be up
                dock = "dock" if open(os.path.join(RUN, "dock-shown")).read() != "0" else "docktrigger"
            except OSError:
                dock = "dock"
            for w in WIDGETS:
                if w == "dock":
                    w = dock
                if f"eww-{w}" not in have:
                    subprocess.run(["eww", "close", w], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    subprocess.run(["eww", "open", w], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        finally:
            healing.release()
    threading.Thread(target=run, daemon=True).start()


def main():
    while True:
        try:
            ev = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            ev.connect(os.path.join(hypr_dir(), ".socket2.sock"))
            update()
            buf = b""
            while True:
                data = ev.recv(4096)
                if not data:
                    break
                buf += data
                if any(e in data for e in HEAL_EVENTS):
                    heal()
                *lines, buf = buf.split(b"\n")
                if any(l.startswith(TRIGGERS) for l in lines):
                    # events come in bursts (e.g. workspace + focus + window): settle, then one update
                    while select.select([ev], [], [], 0.04)[0]:
                        more = ev.recv(4096)
                        if not more:
                            break
                        buf += more
                    buf = buf.rsplit(b"\n", 1)[-1] if b"\n" in buf else buf
                    update()
        except (OSError, TypeError):
            pass
        time.sleep(2)            # Hyprland restarted: reconnect


if __name__ == "__main__":
    main()
