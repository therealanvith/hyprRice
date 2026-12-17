#!/usr/bin/env python3
"""Display panel backend (right-click the night-light icon in waybar).

  display.py status               JSON for the eww panel
  display.py mode srgb|edid|hdr   colour mode (sRGB / Vivid = the panel's full gamut / HDR)
  display.py autohdr              toggle Auto HDR (only in HDR mode)
  display.py shadows N            HDR: SDR gamma 2.04 (0) .. 2.24 = panel's SDR look (50) .. 2.44 (100)
  display.py vivid N              HDR: SDR colours accurate (0) .. vivid like sRGB mode (60) .. extra (100)
  display.py brightness N         SDR: backlight 1-100 %.  HDR: brightness scale 0-100 %
                                  (paper white 20-400 nits + Shadows at the learned ratio)
  display.py step +5|-5           brightness keys, either mode
  display.py video on|off         swap in the fullscreen-video Auto HDR shader (autohdr-video.py)
  display.py hdrcontent on|off    autohdr-guard.py: real HDR video open -> plain shader (no boost)
  display.py compare [on|off]     split screen: left half without, right half with the Auto HDR boost
  display.py night                toggle night light
  display.py warmth N             night light warmth 0-100 (6000 K .. 2500 K)

HDR = a wider range, not a brighter screen. While HDR is on the backlight is
pinned at 100 % (pixel values are absolute nits; the panel needs its full
~617 nits for highlights) and your SDR backlight is restored when you leave.
Normal content is placed between sdr_min_luminance (black: 0.005 nits, the
panel's real black instead of Hyprland's 0.2) and sdr_max_luminance (paper
white, the Brightness slider) — the headroom above is for HDR highlights.
Entering HDR picks a paper white that matches your SDR brightness.

HDR mode (standard HDR10: cm = hdr, BT.2020 + PQ, with the panel's EDID luminance):
  Auto HDR      a screen shader (inverse tone mapping, see ITM_SHADER) stretches
                the top of the SDR range toward the panel's peak for the whole
                desktop: shadows and midtones stay put, paper white lifts ~2x.
                `game -g` adds gamescope's own SDR->HDR for fullscreen games
                (those can bypass the screen shader via direct scanout).
  Auto HDR off  the intensity slider sets how strong that stretch is (0 = plain
                HDR, 100 = paper white up to 4x).
SDR content in HDR is decoded with gamma 2.2, not the sRGB curve (which lifts
blacks and looks washed out).

Settings are saved to ~/.config/hypr/display.lua, which hyprland.lua reads, so
they survive reloads and reboots; changes apply live via hyprctl eval.
"""
import json, math, os, subprocess, sys, time

HOME = os.path.expanduser("~")
STATE = f"{HOME}/.config/hypr/display.lua"
NIGHT = f"{HOME}/.local/bin/nightlight.sh"
WARM_FILE = f"{HOME}/.config/hypr/nightlight-temp"
OUTPUT, MODE, SCALE = "eDP-1", "preferred", 1.5
DEFAULT = {"mode": "srgb", "auto": True, "intensity": 20, "sdr_white": 120, "sdr_backlight": 25, "vivid": 60, "shadows": 30,
           "hdr_bright": 69, "shadow_ratio": 0.294, "shadow_anchor_p": 69, "shadow_anchor_s": 47}
PANEL_SDR_NITS = 390        # measured SDR white at 100 % (amdgpu_bl max 400000 = millinits, linear)
WHITE_MIN, WHITE_MAX = 20, 400
BL = "/sys/class/backlight/amdgpu_bl1"
PENDING = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "display-pending")


def sh(*cmd, timeout=3):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except Exception:
        return ""


def load():
    st = dict(DEFAULT)
    raw = {}
    try:
        with open(STATE) as f:
            for line in f:
                line = line.strip().rstrip(",")
                if "=" in line and not line.startswith(("--", "return")):
                    k, v = (x.strip() for x in line.split("=", 1))
                    raw[k] = v.strip('"') if v.startswith('"') else v
    except FileNotFoundError:
        pass
    mode = raw.get("mode") or raw.get("cm")          # older files only had cm
    st["mode"] = mode if mode in ("srgb", "edid", "hdr") else "srgb"
    st["auto"] = raw.get("auto", "true") != "false"
    for k, lo, hi in (("intensity", 0, 100), ("sdr_white", WHITE_MIN, WHITE_MAX), ("sdr_backlight", 1, 100), ("vivid", 0, 100), ("shadows", 0, 100), ("hdr_bright", 0, 100),
                     ("shadow_anchor_p", 1, 100), ("shadow_anchor_s", 0, 100)):
        try:
            st[k] = min(hi, max(lo, int(float(raw.get(k, DEFAULT[k])))))
        except ValueError:
            pass
    try:
        st["shadow_ratio"] = min(1.0, max(0.0, float(raw.get("shadow_ratio", DEFAULT["shadow_ratio"]))))
    except ValueError:
        pass
    return st


# HDR brightness scale (0-100 %). Paper white goes 20 -> 400 nits on a log
# (perceptual) scale. Brightness no longer changes Shadows: linear, sqrt and
# logistic couplings all over-darkened bright settings; the BT.1886 conversion in
# the shader is relative to paper white, so one gamma suits every brightness.
# (shadow_anchor_* and _logistic are unused leftovers kept for old state files.)
def _logistic(p):
    """Shadows vs brightness: rises through the low range, flat from ~70 % up."""
    return 1 / (1 + math.exp(-0.1 * (p - 35)))


# One brightness % for SDR and HDR, like Windows: SDR = backlight %, HDR = paper
# white of 4 nits per % (the panel's ~400-nit SDR white x the same fraction), so a
# given % looks the same in both modes. (The user's sweet spot, 160 nits, was 40 %.)
NITS_PER_PCT = PANEL_SDR_NITS / 100


def white_for(p):
    return max(WHITE_MIN, round(NITS_PER_PCT * p))


def pct_for(white):
    return round(white / NITS_PER_PCT)


def apply_hdr_bright(st, p):
    """Brightness only moves paper white; Shadows is independent (BT.1886 is relative
    to paper white, so the same gamma looks right at every brightness)."""
    st["hdr_bright"] = min(100, max(0, round(p)))
    st["sdr_white"] = white_for(st["hdr_bright"])


AUTO_STRENGTH = 1.0         # Auto HDR: isolated highlights use the full headroom (up to 4x / panel peak)
MAX_LIFT = 4.0              # (big bright areas like white pages are never boosted)
# Measured (Notebookcheck, Samsung ATNA40CT02 — sibling of this ATNA40CT03 panel):
# SDR 387-391 nits (98 % uniform), HDR 643 nits small area / 615 nits almost-full
# white (very little ABL), black ~0.01 (meter floor; EDID says 0.005), native SDR
# gamma 2.24, 6466 K, sRGB 99.9 % / DCI-P3 98.6 %, PWM 480 Hz.
PEAK_NITS = 615             # shader target: holds even for large highlights (no ABL pumping)
PANEL_PEAK_NITS, PANEL_AVG_NITS, PANEL_MIN_NITS = 643, 615, 0.005
PANEL_SDR_GAMMA = 2.24      # measured: what SDR mode effectively shows
SHADER_DIR = os.path.expanduser("~/.config/hypr/shaders")

ITM_SHADER = """#version 300 es
// Auto HDR: local inverse tone mapping for SDR content on an HDR (PQ) screen.
// Generated by ~/.config/eww/scripts/display.py; edit the template there.
// Hyprland runs the screen shader after its HDR conversion, so pixels arrive
// PQ-encoded (absolute nits). Only SMALL highlights are stretched: a pixel is
// boosted when it is near paper white AND clearly brighter than its
// surroundings (lamps, reflections, sparks). Big bright areas (white pages,
// windows) have equally bright surroundings and stay untouched, which avoids
// glare and the OLED's brightness limiter. Thin features (text, hairlines) are
// skipped too, so white-on-dark text doesn't glow. Luminance only: hues stay put.
precision highp float;
in vec2 v_texcoord;
uniform sampler2D tex;
layout(location = 0) out vec4 fragColor;

const float WHITE = @WHITE@;       // paper white, nits (SDR content brightness slider)
const float PEAK  = @PEAK@;        // panel peak, nits
const float HMAX  = @HMAX@;        // strongest boost for an isolated highlight (x paper white)
const float KNEE  = 0.5;           // below KNEE x WHITE no highlight boost
const float VIDEO = @VIDEO@;       // 1 = fullscreen video: per-pixel curve (no neighbour sampling)
const float SPLIT = @SPLIT@;       // 1 = compare: boost only the right half (divider line in the middle)
const float GAMMA = @GAMMA@;       // SDR decode gamma (2.24 = matches SDR mode; Shadows slider)

const float m1 = 0.1593017578125, m2 = 78.84375, c1 = 0.8359375, c2 = 18.8515625, c3 = 18.6875;
vec3 pqToNits(vec3 e) {
    vec3 n = pow(clamp(e, 0.0, 1.0), vec3(1.0 / m2));
    return pow(max(n - c1, 0.0) / (c2 - c3 * n), vec3(1.0 / m1)) * 10000.0;
}
float pqToNits1(float e) { return pqToNits(vec3(e)).r; }
vec3 nitsToPq(vec3 l) {
    vec3 y = pow(clamp(l / 10000.0, 0.0, 1.0), vec3(m1));
    return pow((c1 + c2 * y) / (1.0 + c3 * y), vec3(m2));
}
const vec3 LUMA = vec3(0.2627, 0.6780, 0.0593);   // BT.2020

// SDR shadows, per ITU-R BT.2408 / BT.1886: Hyprland decodes all SDR with the
// sRGB piecewise curve (render.cm_sdr_eotf = "srgb"), whose linear toe lifts the
// darkest shades. Undo it exactly — re-encode with the sRGB OETF — and decode with
// a pure power law (gamma 2.24 = this panel's measured SDR response by default). Relative to paper white,
// so it looks the same at every brightness. Above paper white nothing changes.
vec3 srgbOetf(vec3 l) {
    return mix(l * 12.92, 1.055 * pow(l, vec3(1.0 / 2.4)) - 0.055, step(vec3(0.0031308), l));
}
vec3 deepen(vec3 L) {
    vec3 r = clamp(L / WHITE, 0.0, 1.0);
    vec3 d = pow(srgbOetf(r), vec3(GAMMA)) * WHITE;
    return mix(d, L, step(WHITE, L));
}

void main() {
    vec4 c = texture(tex, v_texcoord);
    vec3 L = deepen(pqToNits(c.rgb));
    float y = dot(L, LUMA);
    float x = y / WHITE;
    if (SPLIT > 0.5 && abs(v_texcoord.x - 0.5) < 0.0015) { fragColor = vec4(nitsToPq(vec3(WHITE * 0.6)), 1.0); return; }
    if (HMAX <= 1.001 || x <= KNEE) { fragColor = vec4(nitsToPq(L), 1.0); return; }   // always opaque: alpha would blend the final image

    if (SPLIT > 0.5 && v_texcoord.x < 0.5) {                     // compare: left half = no boost
        if (v_texcoord.x > 0.4985) { fragColor = vec4(nitsToPq(vec3(WHITE * 0.6)), 1.0); return; }
        fragColor = vec4(nitsToPq(L), 1.0); return;
    }
    if (VIDEO > 0.5) {
        // Fullscreen video: one smooth curve per pixel. Above the knee the top of the
        // SDR range is stretched toward HMAX x paper white (slope 1 at the knee, so no
        // visible seam). Brightness only: RGB scaled together keeps the exact shade.
        float t = clamp((x - KNEE) / (1.0 - KNEE), 0.0, 1.0);
        float g = (HMAX - KNEE) / (1.0 - KNEE);
        // Above paper white only real HDR content exists (SDR never exceeds it, e.g.
        // YouTube HDR videos): compress [1, top] into [HMAX, top] so its highlights
        // keep their detail under the panel peak instead of being shifted up and clipped.
        float top = PEAK / WHITE;
        float xo = x <= 1.0 ? KNEE + (1.0 - KNEE) * t * (1.0 + (g - 1.0) * t * t)
                            : HMAX + (min(x, top) - 1.0) * (top - HMAX) / max(top - 1.0, 1e-3);
        vec3 v = L * (xo / x);
        float mv = max(v.r, max(v.g, v.b));
        if (mv > PEAK) v *= PEAK / mv;                             // keep the shade at the peak
        fragColor = vec4(nitsToPq(v), 1.0);
        return;
    }

    // surroundings: 12 taps on two rings (~12 and ~36 px), averaged in PQ (perceptual)
    vec2 px = 1.0 / vec2(textureSize(tex, 0));
    float acc = 0.0;
    for (int i = 0; i < 6; i++) {
        float a = float(i) * 1.0471976;                  // 60 degrees
        vec2 d = vec2(cos(a), sin(a));
        acc += dot(texture(tex, v_texcoord + d * 12.0 * px).rgb, LUMA);
        acc += dot(texture(tex, v_texcoord + d.yx * 36.0 * px).rgb, LUMA);
    }
    float around = pqToNits1(acc / 12.0);
    float contrast = y / max(around, 0.5);               // how much brighter than its neighbourhood
    float isolated = smoothstep(1.15, 2.0, contrast);    // 0 = part of a big bright area, 1 = a highlight

    // solid, not thin: text strokes and hairline edges have dark pixels right next
    // to them; real highlights are blobs. Tight 3 px ring must be nearly as bright.
    float inner = 0.0;
    for (int i = 0; i < 6; i++) {
        float a = float(i) * 1.0471976 + 0.5236;         // offset 30 degrees from the outer rings
        inner += dot(texture(tex, v_texcoord + vec2(cos(a), sin(a)) * 3.0 * px).rgb, LUMA);
    }
    float innerNits = pqToNits1(inner / 6.0);
    float solid  = smoothstep(0.35, 0.7, innerNits / max(y, 1e-3));

    float bright = smoothstep(KNEE, 1.0, min(x, 1.0));   // only near paper white and above
    float gain = 1.0 + (HMAX - 1.0) * isolated * solid * bright;

    vec3 o = L * gain;
    float m = max(o.r, max(o.g, o.b));
    if (m > PEAK) o *= PEAK / m;                         // keep the hue at the panel's peak
    fragColor = vec4(nitsToPq(o), 1.0);
}
"""


def write_shader(white, strength, gamma=2.4, video=False, split=False):
    """Write the ITM shader for these settings and return its path. Each version
    gets a unique name, written to a temp file and renamed into place, so Hyprland
    never compiles a half-written file (sliders fire fast); the name change is also
    what makes Hyprland reload it. Older versions are removed."""
    os.makedirs(SHADER_DIR, exist_ok=True)
    hmax = 1 + strength * (min(MAX_LIFT, PEAK_NITS / white) - 1)
    src = (ITM_SHADER.replace("@WHITE@", f"{float(white):.1f}").replace("@PEAK@", f"{float(PEAK_NITS):.1f}")
           .replace("@HMAX@", f"{hmax:.3f}").replace("@GAMMA@", f"{gamma:.3f}")
           .replace("@VIDEO@", "1.0" if video else "0.0").replace("@SPLIT@", "1.0" if split else "0.0"))
    path = os.path.join(SHADER_DIR, f"autohdr-{time.time_ns()}.frag")
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(src)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    # Remove old versions, but NEVER one that is still referenced: the live shader,
    # the paths saved in display.lua (used on reload / login) or a running comparison.
    # (Deleting a referenced file gave "screen shader parser: no such file".)
    keep = {path}
    for ref_file in (STATE, COMPARE_FLAG):
        try:
            txt = open(ref_file).read()
        except OSError:
            continue
        keep.update(w.strip('",') for w in txt.split() if w.strip('",').endswith(".frag"))
    live = sh("hyprctl", "getoption", "decoration:screen_shader").split("str:", 1)[-1].split("\n")[0].strip()
    keep.add(live)
    olds = sorted(f for f in os.listdir(SHADER_DIR) if f.startswith("autohdr-") and f.endswith(".frag"))
    for f in olds[:-6]:
        full = os.path.join(SHADER_DIR, f)
        if full not in keep:
            try:
                os.remove(full)
            except OSError:
                pass
    return path


def derive(st):
    """What Hyprland actually gets for a panel state."""
    if st["mode"] != "hdr":
        return {"cm": st["mode"], "sdrbrightness": 1.0, "sdrsaturation": 1.0, "auto_hdr": 0,
                "sdr_min": 0.2, "sdr_max": 80, "strength": 0, "gamma": 2.2, "damage": 2}
    # Auto HDR is Windows-style: games (gamescope ITM via `game -g`) and mpv (libplacebo
    # ITM) only. The desktop-wide local-contrast shader boost caused halos, tinted
    # whites and shifted greens, so the screen shader only does the SDR shadow
    # conversion now (strength 0). Kept here so it can be re-enabled for experiments.
    strength = 0
    # "Vivid" stretches SDR colours toward the panel's native gamut (150 % of sRGB),
    # like sRGB mode does by sending colours unmapped; real HDR content is untouched
    sat = round(1 + 0.4 * st["vivid"] / 100, 2)
    # standard HDR10 (BT.2020 + PQ), NOT hdredid: hdredid encodes in the panel's native
    # primaries while the signal says BT.2020, so the panel maps colours twice (washed out).
    # The panel's real luminance (EDID) is passed explicitly instead.
    return {"cm": "hdr", "sdrbrightness": 1.0, "sdrsaturation": sat, "auto_hdr": 0,
            "sdr_min": 0.005, "sdr_max": st["sdr_white"], "strength": strength,
            "gamma": round(PANEL_SDR_GAMMA + 0.4 * (st["shadows"] - 50) / 100, 3),   # Shadows: 50 = 2.24 = SDR mode
            "damage": 0 if strength > 0 else 2}   # Auto HDR samples neighbours: needs full redraws (no stale areas)


def backlight_pct():
    try:
        return round(int(open(f"{BL}/brightness").read()) * 100 / int(open(f"{BL}/max_brightness").read()))
    except (OSError, ValueError):
        return 50


# Translucency in HDR: Hyprland blends in linear light there, which makes a
# translucent dark background over a bright wallpaper look far more see-through
# than the same alpha blended in SDR (gamma space). Compensate:
#   alpha_hdr = 1 - (1 - alpha_sdr) ** HDR_ALPHA_EXP
# (2.2 = full compensation looked too solid; 1.5 is the user's pick)
TRANSLUCENT = {"kitty": 0.82, "bar": 0.75, "tip": 0.92, "glass": 0.16, "panel": 0.97}
HDR_ALPHA_EXP = 1.5


def write_translucency(hdr):
    a = {k: (1 - (1 - v) ** HDR_ALPHA_EXP if hdr else v) for k, v in TRANSLUCENT.items()}
    files = {
        f"{HOME}/.config/kitty/opacity.conf": f"background_opacity {a['kitty']:.3f}\n",
        f"{HOME}/.config/waybar/hdr.css": f"@define-color bar_bg alpha(@surface, {a['bar']:.3f});\n"
                                          f"@define-color tip_bg alpha(@surface, {a['tip']:.3f});\n",
        f"{HOME}/.config/eww/_hdr.scss": f"$glass: {a['glass']:.3f};\n$panel: {a['panel']:.3f};\n",
    }
    changed = False
    for path, text in files.items():
        head = ("/* written by ~/.config/eww/scripts/display.py */\n" if path.endswith((".css", ".scss"))
                else "# written by ~/.config/eww/scripts/display.py\n")
        try:
            if open(path).read() == head + text:   # unchanged: don't reload anything
                continue
        except OSError:
            pass
        with open(path, "w") as f:
            f.write(head + text)
        changed = True
    if changed:                                   # reload what reads them
        sh("pkill", "-USR1", "-x", "kitty")       # kitty re-reads its config
        sh("pkill", "-SIGUSR2", "-x", "waybar")
        subprocess.Popen([f"{HOME}/.config/eww/launch.sh"], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def write_state(st, d, shader, base="", video=""):
    """Write ~/.config/hypr/display.lua (read by hyprland.lua at start / reload)."""
    with open(STATE, "w") as f:
        f.write("-- written by ~/.config/eww/scripts/display.py (Display panel); read by hyprland.lua\n"
                "return {\n"
                f'    mode = "{st["mode"]}",\n'
                f'    auto = {"true" if st["auto"] else "false"},\n'
                f'    intensity = {st["intensity"]},\n'
                f'    vivid = {st["vivid"]},\n'
                f'    shadows = {st["shadows"]},\n'
                f'    hdr_bright = {st["hdr_bright"]},\n'
                f'    shadow_anchor_p = {st["shadow_anchor_p"]},\n'
                f'    shadow_anchor_s = {st["shadow_anchor_s"]},\n'
                f'    sdr_white = {st["sdr_white"]},\n'
                f'    sdr_backlight = {st["sdr_backlight"]},\n'
                "    -- derived (what Hyprland gets):\n"
                f'    cm = "{d["cm"]}",\n'
                f'    sdrbrightness = {d["sdrbrightness"]:.2f},\n'
                f'    sdrsaturation = {d["sdrsaturation"]:.2f},\n'
                f'    auto_hdr = {d["auto_hdr"]},\n'
                f'    sdr_min_luminance = {d["sdr_min"]},\n'
                f'    sdr_max_luminance = {d["sdr_max"]},\n'
                f'    screen_shader = "{shader}",\n'
                f'    shader_base = "{base}",\n'
                f'    shader_video = "{video}",\n'
                f'    damage_tracking = {d["damage"]},\n'
                "}\n")


VIDEO_FLAG = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "autohdr-video")
COMPARE_FLAG = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "autohdr-compare")
HDR_FLAG = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "autohdr-hdr-content")


def hdr_content():
    try:
        return open(HDR_FLAG).read().strip() == "1"
    except OSError:
        return False
VIDEO_STRENGTH = 0.5        # fullscreen video: paper white -> ~2.3x at 172 nits (whites ~390 nits)


def video_active():
    try:
        return open(VIDEO_FLAG).read().strip() == "1"
    except OSError:
        return False


def make_shaders(st, d):
    """(active, base, video) shader paths. base = SDR shadow conversion only; video =
    base + per-pixel highlight stretch, swapped in by autohdr-video.py while a
    browser plays a video fullscreen (HDR + Auto HDR on)."""
    try:
        os.remove(COMPARE_FLAG)       # any settings change ends a split-screen comparison
    except OSError:
        pass
    if st["mode"] != "hdr":
        return "", "", ""
    # Auto HDR on: the per-pixel highlight curve for the whole screen (user: the
    # compare view's right half "was perfectly working"). Off: shadow conversion only.
    # While real HDR content is open (autohdr-guard.py sets HDR_FLAG from the media
    # title) the plain shader is used, so HDR video keeps its own highlights.
    base = write_shader(d["sdr_max"], 0, d["gamma"])
    if not st["auto"]:
        return base, base, ""
    boost = write_shader(d["sdr_max"], VIDEO_STRENGTH, d["gamma"], video=True)
    return (base if hdr_content() else boost), base, boost


def save_and_apply(st):
    d = derive(st)
    shader, base, video = make_shaders(st, d)
    write_state(st, d, shader, base, video)
    spec = (f'{{ output = "{OUTPUT}", mode = "{MODE}", position = "0x0", scale = {SCALE}, bitdepth = 10, '
            f'cm = "{d["cm"]}", sdrbrightness = {d["sdrbrightness"]:.2f}, sdrsaturation = {d["sdrsaturation"]:.2f}, '
            f'sdr_min_luminance = {d["sdr_min"]}, sdr_max_luminance = {d["sdr_max"]}'
            + (f', min_luminance = {PANEL_MIN_NITS}, max_luminance = {PANEL_PEAK_NITS}, max_avg_luminance = {PANEL_AVG_NITS}'
               if d["cm"] == "hdr" else "") + ' }')
    sh("hyprctl", "eval", f'hl.config({{ render = {{ cm_auto_hdr = {d["auto_hdr"]}, cm_sdr_eotf = "srgb" }}, debug = {{ damage_tracking = {d["damage"]} }} }})', timeout=5)
    sh("hyprctl", "eval", f"hl.monitor({spec})", timeout=5)
    sh("hyprctl", "eval", f'hl.config({{ decoration = {{ screen_shader = "{shader}" }} }})', timeout=5)
    if st["mode"] == "hdr":
        sh("brightnessctl", "-q", "s", "100%")      # full panel range for highlights
    write_translucency(st["mode"] == "hdr")
    sh("pkill", "-USR1", "-f", "eww/scripts/autohdr-video.py")   # re-check fullscreen video


def apply_white_fast(st):
    """Brightness change in HDR: only paper white + shader (no render config, backlight
    or translucency work) — keeps key presses and slider drags snappy."""
    d = derive(st)
    shader, base, video = make_shaders(st, d)
    write_state(st, d, shader, base, video)
    spec = (f'{{ output = "{OUTPUT}", mode = "{MODE}", position = "0x0", scale = {SCALE}, bitdepth = 10, '
            f'cm = "{d["cm"]}", sdrbrightness = {d["sdrbrightness"]:.2f}, sdrsaturation = {d["sdrsaturation"]:.2f}, '
            f'sdr_min_luminance = {d["sdr_min"]}, sdr_max_luminance = {d["sdr_max"]}, '
            f'min_luminance = {PANEL_MIN_NITS}, max_luminance = {PANEL_PEAK_NITS}, max_avg_luminance = {PANEL_AVG_NITS} }}')
    sh("hyprctl", "eval", f'hl.monitor({spec}); hl.config({{ decoration = {{ screen_shader = "{shader}" }} }})', timeout=5)


def set_mode(st, mode):
    """Switch colour mode, carrying brightness across the SDR <-> HDR boundary."""
    was_hdr, st["mode"] = st["mode"] == "hdr", mode
    if mode == "hdr" and not was_hdr:
        st["sdr_backlight"] = max(1, backlight_pct())
        apply_hdr_bright(st, st["sdr_backlight"])           # same % as SDR
    save_and_apply(st)
    if was_hdr and mode != "hdr":
        st["sdr_backlight"] = max(1, st["hdr_bright"])          # same % as HDR
        sh("brightnessctl", "-q", "s", f'{st["sdr_backlight"]}%')
        save_and_apply(st)


def debounced(value):
    """Sliders fire many times while dragging: only the last value is applied."""
    try:
        with open(PENDING, "w") as f:
            f.write(value)
        time.sleep(0.06)
        with open(PENDING) as f:
            return f.read() == value
    except OSError:
        return True


def warmth_kelvin():
    try:
        return max(2500, min(6000, int(open(WARM_FILE).read().strip())))
    except Exception:
        return 4000


def status():
    st = load()
    mon = {}
    try:
        mon = next(m for m in json.loads(sh("hyprctl", "monitors", "-j")) if m["name"] == OUTPUT)
    except Exception:
        pass
    live_cm = mon.get("colorManagementPreset", "srgb")
    if st["mode"] == "hdr":
        bright = st["hdr_bright"]
        bright_label = f"{bright}%"
    else:
        bright = backlight_pct()
        bright_label = f"{bright}%"
    night = json.loads(sh(NIGHT, "status") or '{"class":"off"}').get("class") == "on"
    k = warmth_kelvin()
    fmt = mon.get("currentFormat", "")
    depth = "10-bit" if "2101010" in fmt else "8-bit" if fmt else ""
    hz = round(mon.get("refreshRate", 60))
    info = " · ".join(x for x in (f'{mon.get("width", 1920)}×{mon.get("height", 1200)}', f"{hz} Hz", depth) if x)
    hdr_now = live_cm.startswith("hdr")
    return {
        "mode": st["mode"], "auto": st["auto"], "intensity": st["intensity"],
        "vivid": st["vivid"], "shadows": st["shadows"], "compare": os.path.exists(COMPARE_FLAG),
        "gamma": f'{PANEL_SDR_GAMMA + 0.4 * (st["shadows"] - 50) / 100:.2f}', "hdr_now": hdr_now, "brightness": bright, "bright_label": bright_label, "night": night, "kelvin": k,
        "warmth": round((6000 - k) * 100 / 3500),
        "info": ("HDR · " if hdr_now else "") + info,
    }


def main():
    cmd, arg = (sys.argv + ["status", ""])[1:3]
    st = load()
    if cmd == "status":
        print(json.dumps(status()))
        return
    if cmd == "mode" and arg in ("srgb", "edid", "hdr"):
        set_mode(st, arg)
    elif cmd == "autohdr":
        st["auto"] = not st["auto"]
        save_and_apply(st)
    elif cmd == "intensity":
        if debounced(f"i{arg}"):
            st["intensity"] = min(100, max(0, int(float(arg))))
            st["auto"] = False
            save_and_apply(st)
    elif cmd == "shadows":
        if debounced(f"s{arg}"):
            st["shadows"] = min(100, max(0, int(float(arg))))
            save_and_apply(st)
    elif cmd == "step":                   # brightness keys: +5 / -5 in either mode
        d = int(float(arg or 0))
        if st["mode"] == "hdr":
            apply_hdr_bright(st, st["hdr_bright"] + d)
            apply_white_fast(st)
        else:
            sh("brightnessctl", "-q", "s", f"{abs(d)}%{'+' if d > 0 else '-'}")
    elif cmd == "vivid":
        if debounced(f"v{arg}"):
            st["vivid"] = min(100, max(0, int(float(arg))))
            save_and_apply(st)
    elif cmd == "compare":                # split screen: left = no boost, right = Auto HDR video boost
        if st["mode"] != "hdr":
            sh("notify-send", "-a", "Display", "Compare needs HDR mode", "Pick the HDR tile first")
            return
        d = derive(st)
        # "on"/"off", or anything else (the panel button passes nothing) = toggle
        on = arg == "on" if arg in ("on", "off") else not os.path.exists(COMPARE_FLAG)
        if on:
            path = write_shader(d["sdr_max"], VIDEO_STRENGTH, d["gamma"], video=True, split=True)
            open(COMPARE_FLAG, "w").write(path)
        else:
            try:
                os.remove(COMPARE_FLAG)
            except OSError:
                pass
            raw = open(STATE).read()
            path = raw.split('screen_shader = "', 1)[1].split('"', 1)[0] if 'screen_shader = "' in raw else ""
        sh("hyprctl", "eval", f'hl.config({{ decoration = {{ screen_shader = "{path}" }} }})', timeout=5)
    elif cmd == "hdrcontent":             # autohdr-guard.py: a real HDR video is open -> no boost
        on = arg == "on"
        with open(HDR_FLAG, "w") as f:
            f.write("1" if on else "0")
        raw = open(STATE).read()
        pick = lambda k: (raw.split(f'{k} = "', 1)[1].split('"', 1)[0] if f'{k} = "' in raw else "")
        path = pick("shader_base") if on else (pick("shader_video") or pick("shader_base"))
        if st["mode"] == "hdr" and path and not os.path.exists(COMPARE_FLAG):
            sh("hyprctl", "eval", f'hl.config({{ decoration = {{ screen_shader = "{path}" }} }})', timeout=5)
    elif cmd == "video":                  # autohdr-video.py: fullscreen browser video on/off
        on = arg == "on"
        with open(VIDEO_FLAG, "w") as f:
            f.write("1" if on else "0")
        raw = open(STATE).read()
        pick = lambda k: (raw.split(f'{k} = "', 1)[1].split('"', 1)[0] if f'{k} = "' in raw else "")
        path = pick("shader_video") if on and pick("shader_video") else pick("shader_base")
        if st["mode"] == "hdr" and path and not os.path.exists(COMPARE_FLAG):   # a running comparison wins
            sh("hyprctl", "eval", f'hl.config({{ decoration = {{ screen_shader = "{path}" }} }})', timeout=5)
    elif cmd == "apply":                  # re-push the saved state (login, after a reload)
        save_and_apply(st)
    elif cmd == "brightness":
        p = min(100, max(0, int(float(arg))))
        if st["mode"] == "hdr":
            if debounced(f"b{arg}"):
                apply_hdr_bright(st, p)
                apply_white_fast(st)
        else:
            sh("brightnessctl", "-q", "s", f"{max(1, p)}%")
    elif cmd == "night":
        sh(NIGHT, "toggle", timeout=6)
    elif cmd == "warmth":
        if not debounced(f"w{arg}"):
            return
        k = round(6000 - min(100, max(0, int(float(arg)))) * 35)
        with open(WARM_FILE, "w") as f:
            f.write(str(k))
        if status()["night"]:
            sh(NIGHT, "on", timeout=6)
    else:
        sys.exit(f"unknown command: {cmd}")


if __name__ == "__main__":
    main()
