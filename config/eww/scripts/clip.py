#!/usr/bin/env python3
"""Clipboard panel backend (Super+Shift+V; history from cliphist).

  clip.py status            JSON for the eww panel: pinned clips first, then recent
  clip.py copy ID           copy a recent clip (cliphist id) and close the panel
  clip.py copy-pin KEY      copy a pinned clip
  clip.py pin ID            pin a recent clip (kept across Clear and restarts)
  clip.py unpin KEY
  clip.py delete ID         remove one recent clip
  clip.py clear             remove every unpinned clip
  clip.py wipe-on-login     run at login: unpinned history doesn't survive a restart

Pinned clips live in ~/.local/share/clip-pins/<key>.bin (+ .json with type and
preview). IDs/keys reaching the shell are digits / hex only.
"""
import hashlib, json, os, re, subprocess, sys

PINS = os.path.expanduser("~/.local/share/clip-pins")
THUMBS = os.path.expanduser("~/.cache/clip-thumbs")
RECENT = 40
IMG_RE = re.compile(r"\[\[ binary data (.*?) \]\]")


def sh(*cmd, input=None):
    return subprocess.run(cmd, input=input, capture_output=True, timeout=10)


def history():
    out = sh("cliphist", "list").stdout.decode(errors="replace")
    rows = []
    for line in out.splitlines():
        if "\t" not in line:
            continue
        cid, prev = line.split("\t", 1)
        if cid.isdigit():
            rows.append((cid, prev))
    return rows


def describe(prev):
    m = IMG_RE.search(prev)
    if m:                                   # e.g. "245 KiB png 1920x1080"
        parts = m.group(1).split()
        return "image", "Image · " + " ".join(parts[-2:]) if len(parts) >= 2 else "Image"
    one = " ".join(prev.split())
    return "text", one[:140]


def thumb(cid):
    os.makedirs(THUMBS, exist_ok=True)
    path = os.path.join(THUMBS, f"{cid}.png")
    if not os.path.exists(path):
        data = sh("cliphist", "decode", input=f"{cid}\t".encode()).stdout
        tmp = path + ".src"
        with open(tmp, "wb") as f:
            f.write(data)
        sh("magick", tmp, "-thumbnail", "96x64^", "-gravity", "center", "-extent", "96x64", path)
        try:
            os.remove(tmp)
        except OSError:
            pass
    return path if os.path.exists(path) else ""


def pins():
    out = []
    if not os.path.isdir(PINS):
        return out
    for f in sorted(os.listdir(PINS)):
        if f.endswith(".json"):
            try:
                meta = json.load(open(os.path.join(PINS, f)))
            except (OSError, ValueError):
                continue
            meta["key"] = f[:-5]
            out.append(meta)
    return sorted(out, key=lambda m: m.get("time", 0), reverse=True)


def status():
    pinned = []
    for m in pins():
        item = {"key": m["key"], "kind": m.get("kind", "text"), "text": m.get("text", "")}
        tp = os.path.join(PINS, m["key"] + ".png")
        item["thumb"] = tp if item["kind"] == "image" and os.path.exists(tp) else ""
        pinned.append(item)
    recent = []
    for cid, prev in history()[:RECENT]:
        kind, text = describe(prev)
        recent.append({"id": cid, "kind": kind, "text": text,
                       "thumb": thumb(cid) if kind == "image" else ""})
    return {"pinned": pinned, "recent": recent, "count": len(recent)}


def copy_bytes(data, kind):
    if kind == "image":
        subprocess.run(["wl-copy", "--type", "image/png"], input=data)
    else:
        subprocess.run(["wl-copy"], input=data)


def close_panel():
    subprocess.Popen([os.path.expanduser("~/.config/eww/scripts/panel.sh"), "close"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    a = sys.argv[1:] + [""]
    cmd, arg = a[0], a[1]
    if cmd in ("", "status"):
        print(json.dumps(status()))
    elif cmd == "copy" and arg.isdigit():
        prev = dict(history()).get(arg, "")
        kind, _ = describe(prev)
        data = sh("cliphist", "decode", input=f"{arg}\t".encode()).stdout
        if kind == "image":                 # cliphist keeps the raw bytes; send them as png
            subprocess.run(["wl-copy"], input=data)
        else:
            copy_bytes(data, "text")
        close_panel()
    elif cmd == "copy-pin" and re.fullmatch(r"[0-9a-f]{16}", arg):
        meta = json.load(open(os.path.join(PINS, arg + ".json")))
        data = open(os.path.join(PINS, arg + ".bin"), "rb").read()
        if meta.get("kind") == "image":
            subprocess.run(["wl-copy"], input=data)
        else:
            copy_bytes(data, "text")
        close_panel()
    elif cmd == "pin" and arg.isdigit():
        prev = dict(history()).get(arg)
        if prev is None:
            return
        kind, text = describe(prev)
        data = sh("cliphist", "decode", input=f"{arg}\t".encode()).stdout
        key = hashlib.sha256(data).hexdigest()[:16]
        os.makedirs(PINS, exist_ok=True)
        with open(os.path.join(PINS, key + ".bin"), "wb") as f:
            f.write(data)
        if kind == "image":
            t = thumb(arg)
            if t:
                with open(t, "rb") as src, open(os.path.join(PINS, key + ".png"), "wb") as dst:
                    dst.write(src.read())
        import time
        json.dump({"kind": kind, "text": text, "time": time.time()}, open(os.path.join(PINS, key + ".json"), "w"))
    elif cmd == "unpin" and re.fullmatch(r"[0-9a-f]{16}", arg):
        for ext in (".json", ".bin", ".png"):
            try:
                os.remove(os.path.join(PINS, arg + ext))
            except OSError:
                pass
    elif cmd == "delete" and arg.isdigit():
        prev = dict(history()).get(arg)
        if prev is not None:
            sh("cliphist", "delete", input=f"{arg}\t{prev}\n".encode())
    elif cmd in ("clear", "wipe-on-login"):
        sh("cliphist", "wipe")
        for f in os.listdir(THUMBS) if os.path.isdir(THUMBS) else []:
            try:
                os.remove(os.path.join(THUMBS, f))
            except OSError:
                pass
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
