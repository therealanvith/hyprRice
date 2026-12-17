#!/usr/bin/env python3
"""Weather + place name for the greeting ("29°C Partly Cloudy|Yelahanka, Bengaluru").

  weather.py            print "<weather>|<place>" (location + weather looked up now)
  weather.py pin        search for your area in a panel-style prompt and pin it
  weather.py unpin      go back to automatic location

Location, best first:
  1. a pinned place (dropped only when a precise GPS/Wi-Fi fix puts you more
     than 40 km from it; IP guesses can't override it)
  2. GeoClue: phone GPS shared over the network, Wi-Fi positioning, else IP
  3. IP geolocation, if GeoClue isn't running
The place name comes from OpenStreetMap (Nominatim) and the weather from
Open-Meteo, both for the exact coordinates. The area part ("Yelahanka, ") is
only shown when the position is accurate to a few km. An IP-only guess shows
no place at all (on mobile data it is often hundreds of km off).
"""
import json, math, os, re, subprocess, sys, time, urllib.parse, urllib.request

UA = {"User-Agent": "hyprrice-greet/1.0 (desktop weather widget)"}
CONF = os.path.expanduser("~/.config/eww/location.json")      # pinned place
NAMES = os.path.expanduser("~/.cache/eww/place-names.json")   # reverse-geocode cache
AREA_MAX_ACCURACY = 3000      # metres: rougher than this shows the city only
PIN_RADIUS_KM = 40

WMO = {0: "Clear", 1: "Mostly Clear", 2: "Partly Cloudy", 3: "Overcast", 45: "Fog", 48: "Fog",
       51: "Light Drizzle", 53: "Drizzle", 55: "Heavy Drizzle", 56: "Freezing Drizzle", 57: "Freezing Drizzle",
       61: "Light Rain", 63: "Rain", 65: "Heavy Rain", 66: "Freezing Rain", 67: "Freezing Rain",
       71: "Light Snow", 73: "Snow", 75: "Heavy Snow", 77: "Snow Grains",
       80: "Showers", 81: "Showers", 82: "Heavy Showers", 85: "Snow Showers", 86: "Snow Showers",
       95: "Thunderstorm", 96: "Thunderstorm", 99: "Thunderstorm"}


def get_json(url, data=None, timeout=10, tries=2):
    """GET/POST JSON; one retry, because a phone hotspot drops the odd request."""
    req = urllib.request.Request(url, data=data, headers=dict(UA, **({"Content-Type": "application/json"} if data else {})))
    for n in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        except (OSError, ValueError):
            if n == tries - 1:
                raise
            time.sleep(1.2)


def dist_km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


# ---------------------------------------------------------------- location
def geoclue(timeout=12):
    """(lat, lon, accuracy_m) from GeoClue, or None."""
    try:
        from gi.repository import Gio, GLib
    except ImportError:
        return None
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
        GC = "org.freedesktop.GeoClue2"

        def call(path, iface, method, args=None, sig=None):
            return bus.call_sync(GC, path, iface, method, args,
                                 GLib.VariantType(sig) if sig else None, 0, timeout * 1000, None)

        client = call("/org/freedesktop/GeoClue2/Manager", GC + ".Manager", "GetClient", None, "(o)").unpack()[0]
        for k, v in (("DesktopId", GLib.Variant("s", "hyprrice-weather")),
                     ("RequestedAccuracyLevel", GLib.Variant("u", 8))):    # 8 = exact
            call(client, "org.freedesktop.DBus.Properties", "Set", GLib.Variant("(ssv)", (GC + ".Client", k, v)))
        loop, out = GLib.MainLoop(), []

        def on_update(_c, _s, _p, _i, _n, params):
            loc = params.unpack()[1]
            get = lambda p: bus.call_sync(GC, loc, "org.freedesktop.DBus.Properties", "Get",
                                          GLib.Variant("(ss)", (GC + ".Location", p)),
                                          GLib.VariantType("(v)"), 0, 5000, None).unpack()[0]
            out.append((get("Latitude"), get("Longitude"), get("Accuracy")))
            # the first fix is often the coarse IP one: give Wi-Fi/GPS a moment to improve it
            if out[-1][2] <= AREA_MAX_ACCURACY:
                loop.quit()
            else:
                GLib.timeout_add_seconds(4, loop.quit)

        bus.signal_subscribe(GC, GC + ".Client", "LocationUpdated", client, None, 0, on_update)
        call(client, GC + ".Client", "Start")
        GLib.timeout_add_seconds(timeout, loop.quit)
        loop.run()
        try:
            call(client, GC + ".Client", "Stop")
        except Exception:
            pass
        return min(out, key=lambda o: o[2]) if out else None
    except Exception:
        return None


def ip_location():
    try:
        j = get_json("https://reallyfreegeoip.org/json/", timeout=6)
        return (float(j["latitude"]), float(j["longitude"]), 25000.0)
    except Exception:
        return None


def pinned():
    try:
        with open(CONF) as f:
            p = json.load(f)
        return (float(p["lat"]), float(p["lon"]))
    except Exception:
        return None


def locate():
    """(lat, lon, accuracy_m, source). IP geolocation is badly off on mobile data
    (a phone hotspot in Hyderabad shows up as Nandyal or Anantapur), so a pinned
    place wins unless a precise GPS/Wi-Fi fix puts you far away from it."""
    auto = geoclue() or ip_location()
    pin = pinned()
    if pin:
        precise_elsewhere = (auto and auto[2] <= AREA_MAX_ACCURACY
                             and dist_km(pin, auto[:2]) > PIN_RADIUS_KM)
        if not precise_elsewhere:
            return (pin[0], pin[1], 0.0, "pin")
    return (*auto, "auto") if auto else None


# ---------------------------------------------------------------- place name
# Suburbs and villages on a city's edge are outside its OSM boundary ("Thumukunta,
# Medchal–Malkajgiri"); people still say "Tumkunta, Hyderabad". Map the metro
# districts around big cities to the city. Add your own here.
METRO = {
    "Hyderabad": "Hyderabad", "Medchal–Malkajgiri": "Hyderabad", "Medchal-Malkajgiri": "Hyderabad",
    "Ranga Reddy": "Hyderabad", "Rangareddy": "Hyderabad", "Sangareddy": "Hyderabad",
    "Bengaluru Urban": "Bengaluru", "Bangalore Urban": "Bengaluru", "Bengaluru Rural": "Bengaluru",
    "Dakshina Kannada": "Mangaluru", "Mumbai Suburban": "Mumbai", "Thane": "Mumbai",
    "Chennai": "Chennai", "Chengalpattu": "Chennai", "Kancheepuram": "Chennai", "Tiruvallur": "Chennai",
    "Pune": "Pune", "Gurugram": "Gurugram", "Gautam Buddha Nagar": "Noida",
}


def clean(s):
    s = re.sub(r"^Ward\s*\d+\s*", "", s or "")
    s = re.sub(r"\s+(mandal|taluk|taluka|taluku|tehsil|City Corporation|Municipal Corporation.*)$", "", s, flags=re.I)
    return s.strip()


def reverse(lat, lon, zoom):
    q = urllib.parse.urlencode({"format": "jsonv2", "lat": f"{lat:.5f}", "lon": f"{lon:.5f}",
                                "zoom": zoom, "accept-language": "en"})
    return get_json("https://nominatim.openstreetmap.org/reverse?" + q).get("address", {})


def place_name(lat, lon, accuracy):
    key = f"{lat:.3f},{lon:.3f},{'area' if accuracy <= AREA_MAX_ACCURACY else 'city'}"
    try:
        with open(NAMES) as f:
            cache = json.load(f)
    except Exception:
        cache = {}
    if key in cache:
        return cache[key]
    a = reverse(lat, lon, 17)
    latin = lambda v: bool(v) and all(ord(ch) < 0x250 for ch in v)   # skip names only in local script
    city = next((a[k] for k in ("city", "town") if latin(a.get(k))), "") or METRO.get(a.get("state_district", ""))
    if not city:                       # villages on a city's edge: ask at city level
        time.sleep(1.1)                # Nominatim allows one request a second
        c = reverse(lat, lon, 10)
        city = c.get("city") or c.get("town") or re.sub(r"\s+(Urban|Rural|District)$", "", a.get("state_district", ""))
    area = next((a[k] for k in ("suburb", "village", "neighbourhood", "quarter", "hamlet", "town")
                 if latin(a.get(k)) and clean(a[k]) and clean(a[k]) != clean(city or "")), "")
    city, area = clean(city), clean(area)
    name = f"{area}, {city}" if area and city and accuracy <= AREA_MAX_ACCURACY else (city or area)
    cache[key] = name
    os.makedirs(os.path.dirname(NAMES), exist_ok=True)
    if len(cache) > 200:
        cache = dict(list(cache.items())[-100:])
    with open(NAMES, "w") as f:
        json.dump(cache, f)
    return name


# ---------------------------------------------------------------- weather
def weather(lat, lon):
    q = urllib.parse.urlencode({"latitude": f"{lat:.4f}", "longitude": f"{lon:.4f}",
                                "current": "temperature_2m,weather_code", "timezone": "auto"})
    cur = get_json("https://api.open-meteo.com/v1/forecast?" + q)["current"]
    return f"{round(cur['temperature_2m'])}°C {WMO.get(cur['weather_code'], '')}".strip()


# ---------------------------------------------------------------- pin / unpin
def area_label(h):
    """("Thumukunta", "Shamirpet, Medchal–Malkajgiri, Telangana") for a search hit,
    naming the area a bus stop / shop / road is in rather than the thing itself."""
    a = h.get("address", {})
    area = next((a[k] for k in ("suburb", "village", "neighbourhood", "quarter", "hamlet", "town", "city")
                 if a.get(k)), h.get("name") or h["display_name"].split(",")[0])
    region = [clean(a.get(k, "")) for k in ("county", "city", "state_district", "state")]
    region = [r for i, r in enumerate(region) if r and r != clean(area) and r not in region[:i]]
    return clean(area) or area, ", ".join(region)


def search_places(text, limit=6):
    """Places first (areas, towns, villages), then anything else, so "Tumkunta
    Hyderabad" offers the area and not just bus stops. OSM spellings differ
    ("Thumukunta"), so the first word alone is tried as a place too."""
    def q(query, settlement):
        params = {"format": "jsonv2", "q": query, "limit": limit, "accept-language": "en", "addressdetails": 1}
        if settlement:
            params["featureType"] = "settlement"
        return get_json("https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(params))
    words = text.split()
    queries = [(text, True), (text, False)] + ([(words[0], True)] if len(words) > 1 else [])
    out, seen = [], set()
    for n, (query, settlement) in enumerate(queries):
        if n:
            time.sleep(1.1)              # Nominatim allows one request a second
        try:
            found = q(query, settlement)
        except Exception:
            if out or n < len(queries) - 1:
                continue                 # keep what the other queries found
            raise
        for h in found:
            h["area"], h["region"] = area_label(h)
            key = (h["area"].lower(), h["region"].lower())
            if key not in seen:          # two bus stops in one village = one result
                seen.add(key)
                out.append(h)
        if len(out) >= limit:
            break
    return out[:limit]


def pin():
    """Panel-style search: type an area, pick the right match from the list.
    Enter on an empty box goes back to automatic location."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import prompt
    cur = ""
    try:
        with open(CONF) as f:
            cur = json.load(f).get("label", "").split(",")[0]
    except Exception:
        pass
    sub = (f"Pinned: {cur}. " if cur else "") + "Type your area, e.g. “Tumkunta Hyderabad”. Empty = automatic."
    with prompt.Prompt("Weather location", sub, hint="Enter to search · click a result to pin it") as p:
        hits = []
        while True:
            kind, value = p.wait()
            if kind == "cancel":
                return False
            if kind == "pick" and 0 <= value < len(hits):
                h = hits[value]
                os.makedirs(os.path.dirname(CONF), exist_ok=True)
                with open(CONF, "w") as f:
                    json.dump({"lat": float(h["lat"]), "lon": float(h["lon"]),
                               "label": f'{h["area"]}, {h["region"]}'}, f)
                return True
            text = (value or "").strip()
            if not text:
                unpin(quiet=True)
                return True
            p.update(busy="Searching…", choices=[], error="")
            try:
                hits = search_places(text)
            except Exception:
                hits = []
                p.update(busy="", error="Search failed. Check your connection and try again.")
                continue
            if not hits:
                p.update(busy="", error=f"Nothing found for “{text}”. Try adding the city.")
                continue
            p.update(busy="", choices=[{"name": h["area"], "sub": h["region"]} for h in hits])


def unpin(quiet=False):
    try:
        os.remove(CONF)
    except FileNotFoundError:
        pass
    if not quiet:
        subprocess.run(["notify-send", "Weather location", "Back to automatic location"])


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd in ("pin", "unpin"):
        changed = pin() if cmd == "pin" else (unpin() or True)
        if not changed:
            return
        # refresh the greeting straight away
        subprocess.Popen([os.path.expanduser("~/.config/eww/scripts/greet.sh"), "--update-eww"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    loc = locate()
    if not loc:
        sys.exit(1)
    lat, lon, acc, _src = loc
    try:
        w = weather(lat, lon)
    except Exception:
        sys.exit(1)
    place = ""
    if acc <= 20000:          # an IP-only guess names the wrong city too often: leave it out
        try:
            place = place_name(lat, lon, acc)
        except Exception:
            pass
    print(f"{w}|{place}")


if __name__ == "__main__":
    main()
