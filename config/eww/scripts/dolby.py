#!/usr/bin/env python3
"""Dolby-style audio control on top of EasyEffects.

Profiles and speaker correction come from the laptop's Windows Dolby DAX3 tuning
(IdeaPad Slim 5 14AKP10, codec subsys 17AA3826). Values there are 1/16 dB.

  dolby.py status            JSON for the eww popup
  dolby.py profile NAME      dynamic|movie|music|game|voice
  dolby.py ieq NAME          off|balanced|detailed|warm
  dolby.py toggle            Dolby on/off (EasyEffects bypass)
  dolby.py sink NAME         make NAME the default output (moves playing streams)
  dolby.py volume N          set default output volume (percent)
  dolby.py apply             rebuild presets and load the right one
  dolby.py watch             follow output changes and keep the preset in step
"""
import json, os, subprocess, sys

HOME = os.path.expanduser("~")
STATE = os.path.join(HOME, ".config/eww/dolby-state.json")
EE = os.path.join(HOME, ".local/share/easyeffects")
FREQS = [47, 141, 234, 328, 469, 656, 844, 1031, 1313, 1688, 2250, 3000, 3750,
         4688, 5813, 7125, 9000, 11250, 13875, 19688]

# speaker correction ("audio-optimizer-bands"), left / right
SPK = {
    "default": ([0, 32, 48, 48, 0, -48, 32, 32, 0, 0, 32, 48, 0, -64, -16, 0, 0, 0, -16, -16],
                [0, 32, 48, 48, 0, -48, 32, 32, 0, 0, 48, 48, 16, -64, -16, 0, 0, 0, -16, -16]),
    "voice":   ([0, 0, 0, 0, 32, -48, 32, 32, 0, 0, 32, 48, 0, -64, -16, 0, 0, 0, 0, 0],
                [0, 0, 0, 0, 32, -48, 32, 32, 0, 0, 48, 48, 16, -64, -16, 0, 0, 0, 0, 0]),
}
# Dolby "intelligent EQ" targets; used as differences from Balanced
IEQ = {
    "balanced": [157, 167, 218, 218, 203, 188, 192, 192, 205, 213, 218, 209, 193, 159, 134, 97, 71, 22, -90, -283],
    "detailed": [150, 142, 188, 216, 189, 195, 202, 199, 210, 225, 230, 236, 235, 235, 214, 165, 112, 49, -24, -217],
    "warm":     [114, 146, 183, 169, 170, 128, 103, 90, 98, 126, 127, 140, 96, 85, 80, 66, 38, -32, -132, -275],
}
# per profile: volume leveler, virtualizer width (0 = off), extra headphone EQ
PROFILES = {
    "dynamic": dict(level=True,  widen=0.35),
    "movie":   dict(level=True,  widen=0.45),
    "music":   dict(level=False, widen=0.0),
    "game":    dict(level=True,  widen=0.40),
    "voice":   dict(level=False, widen=0.0),
}
PRESET = {"speaker": "Dolby Speakers", "headphones": "Dolby Headphones"}


def sh(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True).stdout.strip()


def load_state():
    try:
        return json.load(open(STATE))
    except Exception:
        return {"enabled": True, "profile": "music", "ieq": "off"}


def save_state(s):
    json.dump(s, open(STATE, "w"))


def sinks():
    try:
        data = json.loads(sh("pactl", "-f", "json", "list", "sinks"))
    except Exception:
        return []
    return [d for d in data if d["name"] != "easyeffects_sink"]


def kind(sink_name):
    return "speaker" if sink_name.startswith("alsa_output.pci-0000_04_00.6") else "headphones"


def ieq_curve(name):
    if name not in ("detailed", "warm"):
        return [0.0] * 20
    d = [a - b for a, b in zip(IEQ[name], IEQ["balanced"])]
    mean = sum(d) / len(d)
    return [max(-4.0, min(4.0, (x - mean) / 16 * 0.6)) for x in d]


def q(i):
    lo = FREQS[i - 1] if i else FREQS[0] / 2
    hi = FREQS[i + 1] if i < 19 else FREQS[i] * 1.4
    return round(max(0.7, min(4.0, FREQS[i] / ((hi - lo) / 2))), 2)


def eq_channel(gains):
    return {f"band{i}": {"frequency": float(FREQS[i]), "gain": round(g, 2), "mode": "RLC (BT)",
                         "mute": False, "q": q(i), "slope": "x1", "solo": False,
                         "type": "Bell" if abs(g) > 0.05 else "Off", "width": 4.0}
            for i, g in enumerate(gains)}


def build(state, out):
    prof = PROFILES.get(state["profile"], PROFILES["music"])
    ieq = ieq_curve(state["ieq"])
    if out == "speaker":
        L, R = SPK["voice" if state["profile"] == "voice" else "default"]
        L = [x / 16 for x in L]; R = [x / 16 for x in R]
    else:
        L = [0.0] * 20
        if state["profile"] == "voice":   # clearer speech on headphones
            L = [0, -2, -2, -1, 0, 0, 0, 1, 1.5, 2, 2.5, 2.5, 2, 1, 0, 0, 0, 0, 0, 0]
        R = list(L)
    L = [a + b for a, b in zip(L, ieq)]; R = [a + b for a, b in zip(R, ieq)]
    plugins = {
        "equalizer#0": {"bypass": False, "input-gain": -3.0, "output-gain": 0.0, "mode": "IIR",
                        "num-bands": 20, "split-channels": True, "balance": 0.0,
                        "pitch-left": 0.0, "pitch-right": 0.0,
                        "left": eq_channel(L), "right": eq_channel(R)},
    }
    order = ["equalizer#0"]
    if prof["widen"]:
        plugins["stereo_tools#0"] = {"bypass": False, "input-gain": 0.0, "output-gain": 0.0,
            "mode": "LR > LR (Stereo Default)", "stereo-base": prof["widen"], "balance-in": 0.0,
            "balance-out": 0.0, "slev": 0.0, "mlev": 0.0, "sbal": 0.0, "mpan": 0.0, "delay": 0.0,
            "sc-level": 1.0, "stereo-phase": 0.0, "softclip": False, "mutel": False, "muter": False,
            "phasel": False, "phaser": False, "dry": -100.0, "wet": 0.0}
        order.append("stereo_tools#0")
    if prof["level"]:
        plugins["autogain#0"] = {"bypass": False, "input-gain": 0.0, "output-gain": 0.0,
            "target": -16.0, "silence-threshold": -70.0, "maximum-history": 15,
            "reference": "Geometric Mean (MSI)"}
        order.append("autogain#0")
    plugins["limiter#0"] = {"bypass": False, "input-gain": 0.0, "output-gain": 0.0,
        "mode": "Herm Thin", "oversampling": "None", "dithering": "None",
        "sidechain-type": "Internal", "lookahead": 5.0, "attack": 5.0, "release": 50.0,
        "threshold": -1.0, "stereo-link": 100.0, "alr": False, "gain-boost": True}
    order.append("limiter#0")
    return {"output": {"blocklist": [], "plugins_order": order, **plugins}}


def ensure_autoload(sink):
    k = kind(sink["name"])
    port = sink.get("active_port") or ""
    path = os.path.join(EE, "autoload/output", f"{sink['name']}:{port}.json")
    want = {"device": sink["name"], "device-description": sink["description"],
            "device-profile": port, "preset-name": PRESET[k]}
    try:
        if json.load(open(path)) == want:
            return
    except Exception:
        pass
    json.dump(want, open(path, "w"), indent=4)


def apply():
    s = load_state()
    for k, name in PRESET.items():
        json.dump(build(s, k), open(os.path.join(EE, "output", name + ".json"), "w"), indent=2)
    default = sh("pactl", "get-default-sink")
    cur = next((x for x in sinks() if x["name"] == default), None)
    if not sh("pgrep", "-x", "easyeffects"):
        subprocess.Popen(["easyeffects", "--hide-window"], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    if cur:
        ensure_autoload(cur)
        sh("easyeffects", "-l", PRESET[kind(cur["name"])])
    sh("easyeffects", "-b", "2" if s["enabled"] else "1")


def icon(sink):
    p = sink["properties"]
    if p.get("device.bus") == "bluetooth":
        return "󰋋" if "head" in p.get("device.icon_name", "") else "󰂰"
    if "hdmi" in sink["name"].lower() or "HDMI" in sink["description"] or "pro-output" in sink["name"]:
        return "󰍹"
    return "󰓃"


def status():
    s = load_state()
    default = sh("pactl", "get-default-sink")
    outs = []
    vol, muted = 0, False
    for x in sinks():
        if "pro-output" in x["name"] and x["name"] != default:
            continue   # unused HDMI pro-audio outputs: hide the clutter
        active = x["name"] == default
        if active:
            vols = [v["value_percent"] for v in x["volume"].values()]
            vol = int(vols[0].rstrip("%")) if vols else 0
            muted = x["mute"]
        label = "Laptop Speakers" if kind(x["name"]) == "speaker" else x["description"]
        outs.append({"name": x["name"], "label": label, "icon": icon(x), "active": active})
    out_kind = kind(default) if default else "speaker"
    print(json.dumps({**s, "outputs": outs, "volume": vol, "muted": muted,
                      "kind": "Laptop speakers" if out_kind == "speaker" else "Headphones"}))


BEEP = "/usr/share/sounds/freedesktop/stereo/audio-volume-change.oga"
BEEP_STAMP = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "dolby-beep")


def beep():
    """Windows-style volume tick, played once the slider settles (click or drag).
    A detached waiter plays it unless a newer change arrived in the meantime."""
    import time
    token = str(time.time_ns())
    open(BEEP_STAMP, "w").write(token)
    subprocess.Popen([sys.executable, os.path.abspath(__file__), "beep-after", token],
                     start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def beep_after(token):
    import time
    time.sleep(0.18)
    try:
        if open(BEEP_STAMP).read() != token:
            return   # a newer change will beep instead
    except OSError:
        return
    subprocess.Popen(["paplay", BEEP], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    st = subprocess.run([sys.executable, os.path.abspath(__file__), "status"],
                        capture_output=True, text=True).stdout.strip()
    if st:   # refresh the % label now that the slider has settled
        subprocess.run(["eww", "update", f"dolby={st}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def watch():
    apply()
    p = subprocess.Popen(["pactl", "subscribe"], stdout=subprocess.PIPE, text=True)
    last = sh("pactl", "get-default-sink")
    for line in p.stdout:
        if "'change' on server" in line or "'new' on sink" in line:
            d = sh("pactl", "get-default-sink")
            if d != last:
                last = d
                apply()


def main():
    a = sys.argv[1:] or ["status"]
    s = load_state()
    if a[0] == "status":
        return status()
    if a[0] == "watch":
        return watch()
    if a[0] == "beep-after":
        return beep_after(a[1])
    if a[0] == "profile" and a[1] in PROFILES:
        s["profile"] = a[1]; s["enabled"] = True
    elif a[0] == "ieq" and a[1] in ("off", "balanced", "detailed", "warm"):
        s["ieq"] = a[1]; s["enabled"] = True
    elif a[0] == "toggle":
        s["enabled"] = not s["enabled"]
    elif a[0] == "sink":
        # EasyEffects follows the default output, so apps keep going through it
        sh("pactl", "set-default-sink", a[1])
    elif a[0] == "volume":
        sh("wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{int(float(a[1]))}%")
        beep()
        return
    elif a[0] == "mute":
        sh("wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle")
        return
    save_state(s)
    apply()


if __name__ == "__main__":
    main()
