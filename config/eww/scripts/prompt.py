#!/usr/bin/env python3
"""Panel-style text prompt (eww window `prompt`, see prompt.yuck).

As a library (net.py, weather.py):
    import prompt
    with prompt.Prompt("Wi-Fi password", "Enter the password for Home", password=True) as p:
        kind, value = p.wait()          # ("answer", text) | ("pick", index) | ("cancel", None)
        p.update(busy="Searching…", choices=[{"name": ..., "sub": ...}], error="")

From the command line:
    prompt.py ask TITLE [SUB] [--password]   print the answer (exit 1 if cancelled)

The window's buttons call back into this script (--answer / --pick / --cancel);
the answer goes to the waiting caller through a FIFO in $XDG_RUNTIME_DIR.
Typed text arrives on stdin (a quoted heredoc), never on a command line.
"""
import json, os, select, stat, subprocess, sys

RUN = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
FIFO = os.path.join(RUN, "eww-prompt.fifo")
TIMEOUT = 300   # seconds before an unanswered prompt gives up


def eww(*args):
    subprocess.run(["eww", *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Prompt:
    def __init__(self, title, sub="", password=False, hint="Press Enter"):
        self.state = {"title": title, "sub": sub, "hint": hint, "password": password,
                      "choices": [], "busy": "", "error": ""}

    def __enter__(self):
        try:
            os.unlink(FIFO)
        except FileNotFoundError:
            pass
        os.mkfifo(FIFO, 0o600)
        # O_RDWR keeps the FIFO open with no writer, so reads block instead of hitting EOF
        self.fd = os.open(FIFO, os.O_RDWR | os.O_NONBLOCK)
        self._push()
        eww("open", "prompt-backdrop")
        eww("open", "prompt")
        return self

    def __exit__(self, *exc):
        eww("close", "prompt")
        eww("close", "prompt-backdrop")
        eww("update", 'prompt={"title":"","sub":"","hint":"","password":false,"choices":[],"busy":"","error":""}')
        os.close(self.fd)
        try:
            os.unlink(FIFO)
        except FileNotFoundError:
            pass

    def _push(self):
        st = dict(self.state)
        st["choices"] = [dict(c, i=i) for i, c in enumerate(st["choices"])]
        eww("update", "prompt=" + json.dumps(st))

    def update(self, **kw):
        self.state.update(kw)
        self._push()

    def wait(self):
        buf = b""
        while True:
            r, _, _ = select.select([self.fd], [], [], TIMEOUT)
            if not r:
                return ("cancel", None)
            buf += os.read(self.fd, 65536)
            if b"\n" in buf:
                msg = json.loads(buf.split(b"\n", 1)[0])
                if msg["kind"] == "pick":
                    return ("pick", int(msg["value"]))
                return (msg["kind"], msg.get("value"))


def send(kind, value=None):
    """Called by the window's buttons: hand the result to the waiting Prompt."""
    try:
        if not stat.S_ISFIFO(os.stat(FIFO).st_mode):
            raise FileNotFoundError
        fd = os.open(FIFO, os.O_WRONLY | os.O_NONBLOCK)
    except OSError:                    # nobody waiting (stale window): just close it
        eww("close", "prompt")
        eww("close", "prompt-backdrop")
        return
    with os.fdopen(fd, "wb") as f:
        f.write(json.dumps({"kind": kind, "value": value}).encode() + b"\n")


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    if a[0] == "--answer":
        text = sys.stdin.read()
        send("answer", text[:-1] if text.endswith("\n") else text)
    elif a[0] == "--pick" and len(a) > 1 and a[1].isdigit():
        send("pick", int(a[1]))
    elif a[0] == "--cancel":
        send("cancel")
    elif a[0] == "ask":
        pw = "--password" in a
        rest = [x for x in a[1:] if x != "--password"]
        with Prompt(rest[0] if rest else "", rest[1] if len(rest) > 1 else "", password=pw) as p:
            kind, value = p.wait()
        if kind != "answer":
            sys.exit(1)
        print(value)


if __name__ == "__main__":
    main()
