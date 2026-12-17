#!/usr/bin/env python3
"""Auto-hide for the eww dock (like Windows' "automatically hide the taskbar").

  empty workspace (desktop)  -> dock always shown
  workspace with windows     -> dock hidden; touching the bottom screen edge
                                slides it up OVER the apps (layer "top", not
                                exclusive, so nothing is resized); it hides
                                again once the pointer leaves it

Started by launch.sh. Listens to Hyprland's event socket for the desktop
state and to the FIFO $XDG_RUNTIME_DIR/dock-auto for pointer events sent by
dock-say.sh from the eww widgets:  enter / leave (dock), edge (bottom strip).
Writes $XDG_RUNTIME_DIR/dock-shown ("1"/"0") so hypr-events.py's heal()
re-opens the right window after monitor changes.
"""
import glob, json, os, select, signal, socket, subprocess, time

RUN = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
FIFO = os.path.join(RUN, "dock-auto")
SHOWN = os.path.join(RUN, "dock-shown")
LEAVE_DELAY = 0.35     # s after the pointer leaves the dock before it slides away
PEEK_DELAY = 1.2       # s an edge reveal stays up if the pointer never enters the dock
TRIGGERS = (b"openwindow>>", b"closewindow>>", b"movewindow", b"workspace", b"focusedmon>>",
            b"activespecial>>", b"changefloatingmode>>", b"monitoradded", b"monitorremoved")
signal.signal(signal.SIGPIPE, signal.SIG_DFL)


def hypr_dir():
    sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    if sig:
        return os.path.join(RUN, "hypr", sig)
    dirs = sorted(glob.glob(os.path.join(RUN, "hypr", "*/")), key=os.path.getmtime)
    return dirs[-1].rstrip("/") if dirs else None


def ask(cmd):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(2)
    s.connect(os.path.join(hypr_dir(), ".socket.sock"))
    s.sendall(f"j/{cmd}".encode())
    out = b""
    while chunk := s.recv(65536):
        out += chunk
    s.close()
    return json.loads(out or b"null")


def eww(*args):
    subprocess.run(["eww", *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)


class Dock:
    def __init__(self):
        self.shown = None      # unknown until the first apply
        self.desktop = True
        self.hovered = False
        self.deadline = None   # monotonic time at which to hide (None = no pending hide)

    def set_shown(self, on):
        if on == self.shown:
            return
        self.shown = on
        if on:
            eww("close", "docktrigger")
            eww("open", "dock")
        else:
            self.hovered = False
            eww("close", "dock")
            eww("open", "docktrigger")
        with open(SHOWN, "w") as f:
            f.write("1" if on else "0")

    def apply(self):
        if self.desktop or self.hovered:
            self.deadline = None
            self.set_shown(True)
        elif self.deadline is None and self.shown is not False:
            self.set_shown(False)

    def on_desktop(self, desktop):
        if desktop != self.desktop or self.shown is None:
            self.desktop = desktop
            self.apply()

    def on_msg(self, msg):
        if msg == "enter":
            self.hovered = True
            self.deadline = None
        elif msg == "leave":
            self.hovered = False
            if not self.desktop:
                self.deadline = time.monotonic() + LEAVE_DELAY
        elif msg == "edge" and not self.desktop:
            self.deadline = time.monotonic() + PEEK_DELAY
            self.set_shown(True)
        self.apply()

    def tick(self):
        if self.deadline is not None and time.monotonic() >= self.deadline:
            self.deadline = None
            if not (self.desktop or self.hovered):
                self.set_shown(False)


def desktop_now():
    try:
        return (ask("activeworkspace") or {}).get("windows", 1) == 0
    except Exception:
        return None


def main():
    try:
        os.unlink(FIFO)
    except OSError:
        pass
    os.mkfifo(FIFO, 0o600)
    fifo = os.open(FIFO, os.O_RDWR | os.O_NONBLOCK)   # RDWR: never EOF, writers never block
    dock = Dock()
    ev, buf, fbuf = None, b"", b""
    while True:
        if ev is None:
            try:
                ev = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                ev.connect(os.path.join(hypr_dir(), ".socket2.sock"))
            except (OSError, TypeError):
                ev = None
            d = desktop_now()
            if d is not None:
                dock.on_desktop(d)
        timeout = 2.0 if ev is None else None
        if dock.deadline is not None:
            timeout = max(0.0, dock.deadline - time.monotonic())
        ready = select.select([fifo] + ([ev] if ev else []), [], [], timeout)[0]
        if fifo in ready:
            fbuf += os.read(fifo, 4096)
            *msgs, fbuf = fbuf.split(b"\n")
            for m in msgs:
                dock.on_msg(m.decode(errors="ignore").strip())
        if ev is not None and ev in ready:
            data = ev.recv(4096)
            if not data:
                ev = None           # Hyprland restarted: reconnect
                continue
            buf += data
            *lines, buf = buf.split(b"\n")
            if any(l.startswith(TRIGGERS) for l in lines):
                time.sleep(0.03)    # let a burst of events settle
                d = desktop_now()
                if d is not None:
                    dock.on_desktop(d)
        dock.tick()


if __name__ == "__main__":
    main()
