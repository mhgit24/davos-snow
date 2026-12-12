"""Season snowpack history (Schneedeckenaufbau) at Weissfluhjoch.

Sources, best first, merged into data/season.json and kept across runs:
  1. SLF IMIS station WFJ2 (Weissfluhjoch, 2536 m, flat study plot): measured
     snow depth, air / snow-surface / snow temperatures, humidity, wind.
     The API only serves the last 7 days, so every run stores what it sees.
  2. Model history (Open-Meteo historical forecasts) for days before the
     station archive began. Snow depth is scaled to match the station, the
     snow-surface temperature is estimated (the model has none).
  3. The SLF avalanche bulletin of each day: danger level, avalanche problems,
     SLF's description of the snowpack, and its regional new-snow and wind data.

A simple layer model then follows each snowfall layer through the season and
records what happened to its surface before it was buried (faceting, surface
hoar, crusts, wind). This is a teaching model, not a snow profile: it shows
WHY layers become weak or strong, not exact grain types.
"""

import json
import math
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import config, fetch, i18n
from .i18n import _

TZ = ZoneInfo(config.TIMEZONE)
FILE = Path(__file__).resolve().parent.parent / "data" / "season.json"
STATION = {"code": "WFJ2", "name": "Weissfluhjoch", "elev": 2536, "lat": 46.8296, "lon": 9.8092}
REGION = "CH-5123"  # SLF warning region Davos
IMIS = "https://measurement-api.slf.ch/public/api/imis"
HIST = "https://historical-forecast-api.open-meteo.com/v1/forecast"
HIST_MODELS = ["icon_d2", "icon_seamless", "best_match"]

# thresholds (°C/m, km/h, cm)
GRAD_FACET = 10      # above this, kinetic growth (faceting) dominates
GRAD_STRONG = 20
WIND_DRIFT = 30      # gusts from which loose snow is transported
HN_LAYER = 2         # new snow that makes a new layer


def season_start(today):
    y = today.year if today.month >= 8 else today.year - 1
    return date(y, 10, 1)


def load():
    if FILE.exists():
        return json.loads(FILE.read_text())
    return {"imis": {}, "model": {}, "slf": {}, "slf_weather": {}, "imis_hn": {}}


def save(s):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(s, ensure_ascii=False, indent=0, sort_keys=True))


def dew_point(t, rh):
    if t is None or not rh:
        return None
    a, b = 17.62, 243.12
    g = math.log(max(rh, 1) / 100) + a * t / (b + t)
    return b * g / (a - g)


def _mean(v):
    v = [x for x in v if x is not None]
    return sum(v) / len(v) if v else None


# ---------------------------------------------------------------- station

def update_station(s):
    rows = fetch.get_json(f"{IMIS}/station/{STATION['code']}/measurements", {"period_in_days": 7}, max_age_s=1800)
    by = defaultdict(list)
    for r in rows:
        t = datetime.fromisoformat(r["measure_date"].replace("Z", "+00:00")).astimezone(TZ)
        by[t.date()].append((t, r))
    today = datetime.now(TZ).date()
    for d, rs in by.items():
        if len(rs) < 40 and d != today:
            continue  # first, incomplete day of the 7-day window
        rs.sort(key=lambda x: x[0])
        night = [r for t, r in rs if t.hour < 7]
        g = lambda k, sel=None: [r.get(k) for _, r in rs] if sel is None else [r.get(k) for r in sel]
        hs_end = _mean(g("HS", [r for _, r in rs[-4:]]))
        ta_n, rh_n = _mean(g("TA_30MIN_MEAN", night)), _mean(g("RH_30MIN_MEAN", night))
        dirs = [(r.get("VW_30MIN_MEAN"), r.get("DW_30MIN_MEAN")) for _, r in rs
                if r.get("VW_30MIN_MEAN") is not None and r.get("DW_30MIN_MEAN") is not None]
        u = sum(-v * math.sin(math.radians(w)) for v, w in dirs)
        vv = sum(-v * math.cos(math.radians(w)) for v, w in dirs)
        s["imis"][d.isoformat()] = {
            "hs": hs_end,
            "ta_min": min(filter(None.__ne__, g("TA_30MIN_MEAN")), default=None),
            "ta_max": max(filter(None.__ne__, g("TA_30MIN_MEAN")), default=None),
            "ta_night": ta_n,
            "tss_night": _mean(g("TSS_30MIN_MEAN", night)),
            "tss_min": min(filter(None.__ne__, g("TSS_30MIN_MEAN")), default=None),
            "ts0": _mean(g("TS0_30MIN_MEAN")),
            "ts25": _mean(g("TS25_30MIN_MEAN", night)),
            "rh_night": rh_n,
            "td_night": dew_point(ta_n, rh_n),
            "wind_mean": (_mean(g("VW_30MIN_MEAN")) or 0) * 3.6,
            "wind_night": (_mean(g("VW_30MIN_MEAN", night)) or 0) * 3.6,
            "wind_max": max(filter(None.__ne__, g("VW_30MIN_MAX")), default=0) * 3.6,
            "wind_dir": (math.degrees(math.atan2(-u, -vv)) + 360) % 360 if dirs else None,
            "partial": d == today,
        }
    try:
        for r in fetch.get_json(f"{IMIS}/daily-snow", {"period_in_days": 7}, max_age_s=1800):
            if r.get("station_code") == STATION["code"] and r.get("HN_1D") is not None:
                # the value reported at midnight is the new snow of the day before
                d = date.fromisoformat(r["measure_date"][:10]) - timedelta(days=1)
                s["imis_hn"][d.isoformat()] = r["HN_1D"]
    except Exception:
        pass


# ---------------------------------------------------------------- model history

def update_model(s, start, today):
    have = set(s["imis"]) | set(s["model"])
    need = [start + timedelta(days=i) for i in range((today - start).days)]
    # refetch the last 3 days: model history is filled in with a delay
    need = [d for d in need if d.isoformat() not in have or (today - d).days <= 3]
    need = [d for d in need if d.isoformat() not in s["imis"] or s["imis"][d.isoformat()].get("partial")]
    if not need:
        return
    params = {
        "latitude": STATION["lat"], "longitude": STATION["lon"], "elevation": STATION["elev"],
        "start_date": min(need).isoformat(), "end_date": (today - timedelta(days=1)).isoformat(),
        "hourly": "temperature_2m,relative_humidity_2m,cloud_cover,wind_speed_10m,wind_gusts_10m,"
                  "precipitation,snowfall,snow_depth",
        "timezone": config.TIMEZONE,
    }
    data = None
    for m in HIST_MODELS:
        try:
            data = fetch.get_json(HIST, dict(params, models=m), max_age_s=6 * 3600, retries=2)
            if data.get("hourly") and any(v is not None for v in data["hourly"]["snow_depth"]):
                break
        except Exception:
            data = None
    if not data:
        return
    h = data["hourly"]
    by = defaultdict(list)
    for i, t in enumerate(h["time"]):
        by[t[:10]].append(i)
    for d, idx in by.items():
        if any(h["temperature_2m"][i] is None for i in idx):
            continue
        night = [i for i in idx if int(h["time"][i][11:13]) < 7]
        v = lambda k, sel: [h[k][i] for i in sel]
        temps = v("temperature_2m", idx)
        rain = sum((h["precipitation"][i] or 0) for i in idx if (h["temperature_2m"][i] or 0) > 1)
        sd = [x for x in v("snow_depth", idx[-3:]) if x is not None]
        ta_n, rh_n = _mean(v("temperature_2m", night)), _mean(v("relative_humidity_2m", night))
        s["model"][d] = {
            "hs_raw": (sd[-1] * 100) if sd else None,
            "ta_min": min(temps), "ta_max": max(temps), "ta_night": ta_n,
            "rh_night": rh_n, "td_night": dew_point(ta_n, rh_n),
            "cloud_night": _mean(v("cloud_cover", night)),
            "wind_mean": _mean(v("wind_speed_10m", idx)),
            "wind_night": _mean(v("wind_speed_10m", night)),
            "wind_max": max((x or 0) for x in v("wind_gusts_10m", idx)),
            "hn": sum((x or 0) for x in v("snowfall", idx)),
            "rain": rain,
        }


# ---------------------------------------------------------------- SLF bulletins

def _bulletin_record(data):
    for b in data.get("bulletins", []):
        if not any(r["regionID"] == REGION for r in b.get("regions", [])):
            continue
        from .avalanche import LEVELS, PROBLEMS, SUBDIV, plain
        lv = [LEVELS.get(r.get("mainValue")) for r in b.get("dangerRatings", [])]
        lv = max([x for x in lv if x], default=None)
        sub = next((SUBDIV.get(r.get("customData", {}).get("CH", {}).get("subdivision"), "")
                    for r in b.get("dangerRatings", []) if LEVELS.get(r.get("mainValue")) == lv), "")
        weather = []
        for w in b.get("customData", {}).get("CH", {}).get("weather", []):
            ns = {n.get("elevationM"): n.get("snowCm") for n in w.get("newSnow", [])}
            temps = [x["valueC"] for x in w.get("timeSeries", {}).get("temperatures", []) if x.get("valueC") is not None]
            weather.append({"end": w["period"]["end"][:10], "hn2500": ns.get(2500), "hn1500": ns.get(1500),
                            "wind": (w.get("wind") or {}).get("speedKmh"),
                            "wind_dir": (w.get("wind") or {}).get("direction"),
                            "t2000_min": min(temps) if temps else None, "t2000_max": max(temps) if temps else None})
        return {
            "level": lv, "sub": sub,
            "problems": [{"type": PROBLEMS.get(p.get("problemType"), p.get("problemType")),
                          "raw": p.get("problemType"),
                          "lower": (p.get("elevation") or {}).get("lowerBound"),
                          "aspects": p.get("aspects", [])} for p in b.get("avalancheProblems", [])],
            "snowpack": plain((b.get("snowpackStructure") or {}).get("comment")),
            "weather": weather,
        }
    return None


def update_bulletins(s, start, today):
    for i in range((today - start).days + 1):
        d = start + timedelta(days=i)
        key = d.isoformat()
        recent = (today - d).days <= 1
        old = s["slf"].get(key)
        if old is not None and not recent:
            # older records may still lack SLF's German text
            if not old.get("none") and old.get("snowpack") and "snowpack_de" not in old:
                old["snowpack_de"] = _snowpack_text(key, "de", recent)
            continue
        try:
            data = fetch.get_json(config.SLF_BULLETIN_URL, {"activeAt": f"{key}T12:00:00Z"},
                                  max_age_s=3600 if recent else 30 * 86400)
        except Exception:
            continue
        rec = _bulletin_record(data)
        if rec and rec.get("snowpack"):
            rec["snowpack_de"] = _snowpack_text(key, "de", recent)
        s["slf"][key] = rec or {"none": True}
        for w in (rec or {}).get("weather", []):
            s["slf_weather"][w["end"]] = w


def _snowpack_text(key, lang, recent):
    """SLF's snowpack description for one day in another language ('' if unavailable)."""
    try:
        data = fetch.get_json(config.SLF_BULLETIN_URL_LANG.format(lang=lang), {"activeAt": f"{key}T12:00:00Z"},
                              max_age_s=3600 if recent else 30 * 86400)
    except Exception:
        return ""
    rec = _bulletin_record(data)
    return (rec or {}).get("snowpack", "")


# ---------------------------------------------------------------- merged daily series

def daily_series(s, start, today):
    """One record per day with the best available value for each quantity."""
    # scale model snow depth to the station where both exist
    pairs = [(s["imis"][d]["hs"], s["model"][d]["hs_raw"]) for d in s["imis"]
             if d in s["model"] and s["imis"][d].get("hs") and s["model"][d].get("hs_raw")
             and s["imis"][d]["hs"] > 10 and s["model"][d]["hs_raw"] > 5]
    ratios = sorted(a / b for a, b in pairs)
    calib = min(3.0, max(0.5, ratios[len(ratios) // 2])) if ratios else 1.0

    days = []
    for i in range((today - start).days + 1):
        d = start + timedelta(days=i)
        k = d.isoformat()
        im, mo, sw = s["imis"].get(k), s["model"].get(k), s["slf_weather"].get(k)
        rec = {"date": k, "src": "station" if im else "model" if mo else None}
        if im:
            rec.update({x: im.get(x) for x in ("hs", "ta_min", "ta_max", "ta_night", "tss_night", "tss_min",
                                               "rh_night", "td_night", "wind_mean", "wind_night", "wind_max",
                                               "wind_dir", "ts0")})
            rec["tss_est"] = False
        elif mo:
            rec.update({x: mo.get(x) for x in ("ta_min", "ta_max", "ta_night", "rh_night", "td_night",
                                               "wind_mean", "wind_night", "wind_max")})
            rec["hs"] = mo["hs_raw"] * calib if mo.get("hs_raw") is not None else None
            # snow-surface temperature at night, estimated: a clear, calm night
            # cools the surface 15–20 °C below the air (radiation), clouds and wind limit that
            cl = (mo.get("cloud_night") or 0) / 100
            wn = mo.get("wind_night") or 0
            if rec["ta_night"] is not None:
                rec["tss_night"] = rec["ta_night"] - (1.5 + 15 * (1 - cl) * (1 - min(wn / 40, 0.7)))
            rec["cloud_night"] = mo.get("cloud_night")
            rec["tss_est"] = True
        else:
            continue
        # new snow: station observation > SLF regional value at 2500 m > model
        hn = s["imis_hn"].get(k)
        prev = s["imis"].get((d - timedelta(days=1)).isoformat())
        if hn is None and im and prev and im.get("hs") is not None and prev.get("hs") is not None:
            hn = max(0.0, im["hs"] - prev["hs"])   # lower bound: depth gain on the day
        if hn is None and sw and sw.get("hn2500") is not None:
            hn = sw["hn2500"]
        if hn is None and mo:
            hn = mo.get("hn", 0) * calib
        rec["hn"] = hn or 0
        rec["rain"] = (mo or {}).get("rain", 0) or 0
        b = s["slf"].get(k)
        if b and not b.get("none"):
            rec["level"], rec["sub"] = b["level"], b["sub"]
            rec["problems"] = [p["raw"] for p in b["problems"]]
        # temperature gradient through the snowpack (ground ~0 °C below the snow)
        hs = rec.get("hs")
        if hs and hs >= 10 and rec.get("tss_night") is not None:
            base = rec.get("ts0") if rec.get("ts0") is not None else 0.0
            rec["grad"] = max(0.0, (base - rec["tss_night"]) / (hs / 100))
        days.append(rec)
    return days, calib


# ---------------------------------------------------------------- layer model

TYPES = {
    "new": ("New snow", "#ffffff"),
    "settled": ("Settled snow (rounded grains)", "#cfe0f3"),
    "slab": ("Wind slab", "#a99bd9"),
    "facets": ("Faceted snow (kantig)", "#f4a340"),
    "depth": ("Depth hoar (Schwimmschnee)", "#d9541e"),
    "hoar": ("Buried surface hoar on top", "#c40e52"),
    "crust": ("Melt-freeze crust", "#4a4a4a"),
}
WEAK = {"facets", "depth", "hoar"}


def classify(layer, is_base, age):
    if layer["hoar"] and layer["buried"]:
        return "hoar"
    if layer["facet"] >= 12 and is_base:
        return "depth"
    if layer["facet"] >= 4:
        return "facets"
    if layer["crust"]:
        return "crust"
    if layer["wind"] and age <= 30:
        return "slab"
    return "new" if age < 3 else "settled"


def run_layers(days):
    """Step through the season; returns per-day stacks and the season's events."""
    layers, stacks, events = [], [], []
    prev_hs = 0
    for i, r in enumerate(days):
        d = date.fromisoformat(r["date"])
        hs, hn = r.get("hs"), r.get("hn", 0)
        ev = []
        if hs is not None and hs < 3:
            if layers:
                ev.append(("meltout", _("Snowpack melted away")))
            layers = []
        if hn >= HN_LAYER and (hs is None or hs >= 3):
            loose = sum(x.get("hn", 0) for x in days[max(0, i - 2):i + 1])
            windy = (r.get("wind_max") or 0) >= WIND_DRIFT + 10 or (r.get("wind_mean") or 0) >= 25
            storm = i > 0 and days[i - 1].get("hn", 0) >= HN_LAYER and layers and not layers[-1]["buried"]
            if storm:   # same storm: the layer just gets thicker
                layers[-1]["thick"] += hn
                layers[-1]["hn"] += hn
                layers[-1]["wind"] = layers[-1]["wind"] or windy
            else:
                if layers:
                    layers[-1]["buried"] = True
                layers.append({"date": r["date"], "thick": hn, "hn": hn, "facet": 0, "hoar": 0,
                               "crust": False, "wind": windy, "buried": False})
            ev.append(("snow", _("{cm} cm new snow with wind" if windy else "{cm} cm new snow", cm=f"{hn:.0f}")))
        elif not layers and hs and hs >= 5:
            layers.append({"date": r["date"], "thick": hs, "hn": hs, "facet": 0, "hoar": 0,
                           "crust": False, "wind": False, "buried": False})
        if layers:
            snowing = hn >= 1
            g = r.get("grad")
            # wind transport of loose snow forms slabs even without new snow
            loose = sum(x.get("hn", 0) for x in days[max(0, i - 3):i])
            if not snowing and (r.get("wind_max") or 0) >= WIND_DRIFT + 10 and loose >= 5:
                layers[-1]["wind"] = True
                ev.append(("drift", _("Wind drifts loose snow into slabs")))
            if g is not None and g >= GRAD_FACET and not snowing:
                step = 2 if g >= GRAD_STRONG else 1
                if (hs or 0) < 50:
                    for L in layers:          # thin snowpack: recrystallises throughout
                        L["facet"] += step
                else:                         # deeper snowpack: the top ~25 cm (near-surface facets)
                    depth = 0
                    for L in reversed(layers):
                        L["facet"] += step
                        depth += L["thick"]
                        if depth >= 25:
                            break
                ev.append(("facet", _("Faceting (gradient {g} °C/m)", g=f"{g:.0f}")))
            elif g is not None and g < 5 and (r.get("ta_max") or -20) > -8:
                for L in layers:              # weak gradient: grains round and bond (slowly)
                    L["facet"] = max(0, L["facet"] - 0.25)
            # surface hoar: clear, calm, humid night, surface colder than the dew point
            clear = (r.get("ta_night") - r.get("tss_night") >= 6) if (r.get("tss_night") is not None and r.get("ta_night") is not None and not r.get("tss_est")) \
                else (r.get("cloud_night") is not None and r["cloud_night"] <= 25)
            humid = (r.get("tss_night") is not None and r.get("td_night") is not None and r["tss_night"] <= r["td_night"] - 1) \
                and (r.get("rh_night") or 0) >= 45
            if not snowing and clear and humid and (r.get("wind_night") or 99) <= 12:
                layers[-1]["hoar"] += 1
                ev.append(("hoar", _("Surface hoar can grow (clear, calm, humid night)")))
            # crust: melt (air above 0 °C at 2500 m) or rain, then refreeze
            if (r.get("ta_max") or -99) >= 1.0 or (r.get("rain") or 0) >= 1:
                if not layers[-1]["crust"]:
                    ev.append(("crust", _("Melt-freeze crust at the surface") if (r.get("rain") or 0) < 1 else _("Rain on snow: crust")))
                layers[-1]["crust"] = True
            # settlement, then match the measured or modelled depth
            for L in layers:
                age = (d - date.fromisoformat(L["date"])).days
                L["thick"] *= 0.90 if age < 3 else 0.985
            tot = sum(L["thick"] for L in layers)
            if hs and tot > 0:
                f = hs / tot
                for L in layers:
                    L["thick"] *= f
        # stack snapshot (bottom → top)
        snap = []
        for j, L in enumerate(layers):
            age = (d - date.fromisoformat(L["date"])).days
            snap.append({"date": L["date"], "t": round(L["thick"], 1), "k": classify(L, j == 0, age),
                         "facet": L["facet"], "hoar": L["hoar"], "crust": L["crust"], "wind": L["wind"]})
        stacks.append(snap)
        events.append(ev)
        prev_hs = hs or prev_hs
    return stacks, events


# ---------------------------------------------------------------- analysis for the page

def weak_layers(stack, days):
    """Weak zones in today's stack (adjacent weak layers grouped), each with a
    simplified threshold check in the spirit of the Swiss 'Nietentest' (lemons)."""
    total = sum(L["t"] for L in stack)
    recent_load = sum(r.get("hn", 0) for r in days[-3:])
    today = date.fromisoformat(days[-1]["date"])
    zones, cur, depth = [], None, 0.0
    for j in range(len(stack) - 1, -1, -1):          # top → bottom
        L = stack[j]
        weak = L["k"] in WEAK and j < len(stack) - 1
        if weak:
            if cur is None:
                cur = {"top": depth, "layers": [], "above_date": stack[j + 1]["date"]}
            cur["layers"].append(L)
        elif cur is not None:
            zones.append(cur)
            cur = None
        depth += L["t"]
    if cur is not None:
        zones.append(cur)
    out = []
    for z in zones:
        ls = z["layers"]
        kinds = [L["k"] for L in ls]
        main = "hoar" if "hoar" in kinds else "depth" if "depth" in kinds else "facets"
        above = z["top"]
        days_buried = (today - date.fromisoformat(z["above_date"])).days
        checks = [
            (_("Persistent weak grains"), True, _("{name}: these stay weak for weeks", name=_(TYPES[main][0]))),
            (_("Within reach of a skier (less than 1 m deep)"), above < 100, _("top of the weak zone about {cm} cm deep", cm=f"{above:.0f}")),
            (_("A slab on top (20 cm or more)"), above >= 20, _("{cm} cm of snow above it", cm=f"{above:.0f}")),
            (_("Recently loaded (buried in the last 3 weeks, or 20+ cm new snow in 3 days)"),
             days_buried <= 21 or recent_load >= 20, _("buried {n} days ago, {cm} cm new snow in 3 days", n=days_buried, cm=f"{recent_load:.0f}")),
            (_("Thin snowpack overall (less than 1 m)"), total < 100, _("total depth {cm} cm", cm=f"{total:.0f}")),
        ]
        names = {"hoar": _("buried surface hoar"), "depth": _("depth hoar"), "facets": _("faceted snow")}
        present = [k for k in ("facets", "depth", "hoar") if k in kinds]
        if len(present) == 1:
            label = {"hoar": _("Buried surface hoar"), "depth": _("Depth hoar at the base"), "facets": _("Faceted old snow")}[present[0]]
        else:
            label = _("Weak old snow: {names}", names=", ".join(names[k] for k in present))
        out.append({"kind": main, "label": label, "from": min(L["date"] for L in ls), "to": max(L["date"] for L in ls),
                    "depth": above, "thick": sum(L["t"] for L in ls), "buried_on": z["above_date"],
                    "checks": checks, "score": sum(1 for _, ok, _ in checks if ok)})
    return out


def story(days, events):
    """Group the season into chapters with plain-language explanations."""
    chapters = []
    i = 0
    n = len(days)
    while i < n:
        r = days[i]
        if r.get("hn", 0) >= HN_LAYER:
            j = i
            while j + 1 < n and days[j + 1].get("hn", 0) >= HN_LAYER:
                j += 1
            tot = sum(days[k]["hn"] for k in range(i, j + 1))
            wmax = max((days[k].get("wind_max") or 0) for k in range(i, j + 1))
            tmin = min((days[k].get("ta_min") or 0) for k in range(i, j + 1))
            kind = "load" if tot >= 20 else "snow"
            wind_part = wmax >= WIND_DRIFT + 10
            slab_part = tot >= 20 and i > 0
            if wind_part and slab_part:
                text = _("{cm} cm of [[new snow|neuschnee]] fell, with wind gusts up to {kmh} km/h: [[wind slabs|triebschnee]] "
                         "formed on the downwind slopes. It fell on top of the existing snow and is now the [[slab|brett]] "
                         "that sits on whatever weak layer lies underneath.", cm=f"{tot:.0f}", kmh=f"{wmax:.0f}")
            elif wind_part:
                text = _("{cm} cm of [[new snow|neuschnee]] fell, with wind gusts up to {kmh} km/h: [[wind slabs|triebschnee]] "
                         "formed on the downwind slopes.", cm=f"{tot:.0f}", kmh=f"{wmax:.0f}")
            elif slab_part:
                text = _("{cm} cm of [[new snow|neuschnee]] fell. It fell on top of the existing snow and is now the "
                         "[[slab|brett]] that sits on whatever weak layer lies underneath.", cm=f"{tot:.0f}")
            else:
                text = _("{cm} cm of [[new snow|neuschnee]] fell.", cm=f"{tot:.0f}")
            if tmin <= -8:
                text += " " + _("It was cold, so the new snow settles and bonds slowly.")
            chapters.append({"start": days[i]["date"], "end": days[j]["date"], "kind": kind, "text": text})
            i = j + 1
            continue
        # dry spell
        j = i
        while j + 1 < n and days[j + 1].get("hn", 0) < HN_LAYER:
            j += 1
        span = days[i:j + 1]
        snowy = [x for x in span if (x.get("hs") or 0) >= 10]
        if len(span) >= 3 and snowy:
            fac = [x for x in snowy if (x.get("grad") or 0) >= GRAD_FACET]
            hoar = sum(1 for k in range(i, j + 1) for e in events[k] if e[0] == "hoar")
            crust = sum(1 for k in range(i, j + 1) for e in events[k] if e[0] == "crust")
            hs_mean = sum(x["hs"] for x in snowy) / len(snowy)
            gmax = max((x.get("grad") or 0) for x in snowy)
            parts = []
            if len(fac) >= 3:
                kw = dict(n=len(fac), g=f"{gmax:.0f}", cm=f"{hs_mean:.0f}")
                if hs_mean < 60:
                    parts.append(_("{n} nights with a strong [[temperature gradient|temperaturgradient]] (up to {g} °C/m) "
                                   "in a thin snowpack of about {cm} cm: [[faceting|aufbauend]] turned the snow into loose, "
                                   "sugary [[facets|kantig]] right down to the ground ([[depth hoar|schwimmschnee]] forms like this)", **kw))
                elif hs_mean < 80:
                    parts.append(_("{n} nights with a strong [[temperature gradient|temperaturgradient]] (up to {g} °C/m) "
                                   "in a thin snowpack of about {cm} cm: [[faceting|aufbauend]] turned the snow into loose, "
                                   "sugary [[facets|kantig]] near the surface", **kw))
                else:
                    parts.append(_("{n} nights with a strong [[temperature gradient|temperaturgradient]] (up to {g} °C/m) "
                                   "in a snowpack of about {cm} cm: [[faceting|aufbauend]] turned the snow into loose, "
                                   "sugary [[facets|kantig]] near the surface", **kw))
            if hoar:
                parts.append(_("{n} clear, calm nights where [[surface hoar|oberflaechenreif]] could grow", n=hoar))
            if crust:
                parts.append(_("{n} warm days that formed a [[melt-freeze crust|kruste]]", n=crust) if crust > 1
                             else _("1 warm day that formed a [[melt-freeze crust|kruste]]"))
            if not parts:
                parts.append(_("mild or cloudy weather with a weak gradient: the snow [[settled|setzung]] and "
                               "[[rounded|abbauend]], which makes it stronger"))
                kind = "good"
            else:
                kind = "weak"
            chapters.append({"start": days[i]["date"], "end": days[j]["date"], "kind": kind,
                             "text": _("Dry spell: {parts}.", parts="; ".join(parts))})
        i = j + 1
    return chapters


def slf_history(s, start, today):
    """SLF's own snowpack description through the season, one entry per change."""
    out, last = [], None
    for i in range((today - start).days + 1):
        k = (start + timedelta(days=i)).isoformat()
        b = s["slf"].get(k)
        if not b or b.get("none") or not b.get("snowpack"):
            continue
        if b["snowpack"] != last:
            text = (b.get("snowpack_de") or b["snowpack"]) if i18n.LANG == "de" else b["snowpack"]
            out.append({"date": k, "level": b["level"], "sub": b["sub"], "text": text,
                        "problems": sorted({_(p["type"]) for p in b["problems"]})})
            last = b["snowpack"]
    return out


def build(today=None, update=True):
    today = today or datetime.now(TZ).date()
    start = season_start(today)
    s = load()
    if update:
        for step, args in ((update_station, (s,)), (update_bulletins, (s, start, today)),
                           (update_model, (s, start, today))):
            try:
                step(*args)
            except Exception as e:
                print(f"warning: snowpack {step.__name__}: {e}")
        save(s)
    days, calib = daily_series(s, start, today)
    # start the season view a few days before the first snowpack
    first = next((i for i, r in enumerate(days) if (r.get("hs") or 0) >= 5), None)
    if first is None:
        return {"days": [], "stacks": [], "events": [], "weak": [], "story": [], "slf": [], "calib": calib}
    days = days[max(0, first - 3):]
    stacks, events = run_layers(days)
    return {"days": days, "stacks": stacks, "events": events,
            "weak": weak_layers(stacks[-1], days) if stacks else [],
            "story": story(days, events), "slf": slf_history(s, start, today),
            "calib": calib, "station": STATION,
            "first_station_day": min(s["imis"]) if s["imis"] else None}
