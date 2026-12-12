"""Forecast weather maps for Europe, every 12 hours for the next 7 days.

Each map shows the ECMWF ensemble mean:
  - 500 hPa height (shading): troughs (blue) and ridges (red) that steer the weather
  - surface pressure (black isobars) with H / L centres
  - 12 h precipitation (green to purple)
  - dots where the ensemble members disagree strongly about the 500 hPa pattern
and comes with a short automatic explanation of what it means for Davos.
"""

import json
import math
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

from . import config, fetch, i18n
from .i18n import _
from .patterns import PATTERNS

# Map area and grid (2.5° keeps the request small enough for the free API)
LATS = [32 + 2.5 * i for i in range(15)]      # 32 .. 67 °N
LONS = [-25 + 2.5 * j for j in range(25)]     # 25 °W .. 35 °E
DAVOS = (46.8, 9.83)
MODEL = "ecmwf_ifs025"
VARS = ["geopotential_height_500hPa", "pressure_msl", "precipitation"]
HOURS = 168
TZ = ZoneInfo(config.TIMEZONE)

# Named places used in the explanations (nearest one is picked)
PLACES = [
    ("Iceland", 65, -19), ("the Atlantic south of Iceland", 58, -22),
    ("the Atlantic west of Ireland", 53, -18), ("the Azores", 38, -24),
    ("the British Isles", 54, -3), ("the North Sea", 56, 4), ("southern Norway", 61, 8),
    ("Sweden", 63, 16), ("Finland", 63, 27), ("the Baltic Sea", 57, 19),
    ("Denmark", 56, 10), ("northern Germany", 53, 10), ("southern Germany", 49, 10),
    ("Poland", 52, 20), ("western Russia", 56, 33), ("Ukraine", 49, 31),
    ("the Bay of Biscay", 45, -5), ("Portugal", 39, -9), ("Spain", 40, -3),
    ("France", 47, 2), ("the Benelux", 51, 5), ("the Alps", 46.5, 10),
    ("the Gulf of Genoa", 44, 9), ("the western Mediterranean", 39, 5),
    ("Italy", 42, 13), ("the Adriatic", 43, 16), ("the Balkans", 44, 21),
    ("Hungary", 47, 19), ("the Black Sea", 43, 34), ("Greece", 39, 22),
    ("North Africa", 34, 3), ("Morocco", 33, -6), ("Corsica", 42, 9),
]


def place(lat, lon):
    def dist(p):
        return math.hypot((p[1] - lat), (p[2] - lon) * math.cos(math.radians(lat)))
    return _(min(PLACES, key=dist)[0])


def compass(deg):
    return ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][int((deg % 360) / 45 + 0.5) % 8]


# ---------------------------------------------------------------- data

def fetch_grid():
    """One request per variable (all three at once is too large for the API).
    Returns point entries with the variables merged."""
    la, lo = [], []
    for a in LATS:
        for b in LONS:
            la.append(a)
            lo.append(b)
    import time
    merged = None
    for n, var in enumerate(VARS):
        params = {
            "latitude": ",".join(map(str, la)), "longitude": ",".join(map(str, lo)),
            "hourly": var, "models": MODEL, "forecast_days": 8,
            "temporal_resolution": "hourly_6", "timezone": "UTC",
        }
        data = fetch.get_json(config.ENSEMBLE_URL, params, post=True)
        # each grid point counts as one call; the free API allows 600 calls a minute
        if not fetch.LAST_FROM_CACHE and n < len(VARS) - 1:
            time.sleep(65)
        data = data if isinstance(data, list) else [data]
        if merged is None:
            merged = data
        else:
            for m, d in zip(merged, data):
                m["hourly"].update({k: v for k, v in d["hourly"].items() if k != "time"})
    return merged


def to_arrays(data):
    """-> times, {var: array[member, time, lat, lon]}"""
    times = [datetime.fromisoformat(t).replace(tzinfo=timezone.utc) for t in data[0]["hourly"]["time"]]
    ny, nx = len(LATS), len(LONS)
    out = {}
    for var in VARS:
        members = sorted({int(m.group(1)) if (m := re.match(r"_member(\d+)", k[len(var):])) else 0
                          for k in data[0]["hourly"] if k == var or k.startswith(var + "_")})
        arr = np.full((len(members), len(times), ny * nx), np.nan)
        for pi, entry in enumerate(data):
            h = entry["hourly"]
            for mi, m in enumerate(members):
                key = var if m == 0 else f"{var}_member{m:02d}"
                vals = h.get(key)
                if vals is not None:
                    arr[mi, :, pi] = [np.nan if v is None else v for v in vals]
        out[var] = arr.reshape(len(members), len(times), ny, nx)
    return times, out


# ---------------------------------------------------------------- analysis

def bilinear(field, lat, lon):
    fy = (lat - LATS[0]) / 2.5
    fx = (lon - LONS[0]) / 2.5
    y0, x0 = int(fy), int(fx)
    dy, dx = fy - y0, fx - x0
    f = field
    return float(f[y0, x0] * (1 - dy) * (1 - dx) + f[y0 + 1, x0] * dy * (1 - dx)
                 + f[y0, x0 + 1] * (1 - dy) * dx + f[y0 + 1, x0 + 1] * dy * dx)


def upper_flow(z):
    """Geostrophic wind at 500 hPa over Davos from the height gradient."""
    lat, lon = DAVOS
    d = 2.5
    dzdx = (bilinear(z, lat, lon + d) - bilinear(z, lat, lon - d)) / (2 * d * 111e3 * math.cos(math.radians(lat)))
    dzdy = (bilinear(z, lat + d, lon) - bilinear(z, lat - d, lon)) / (2 * d * 111e3)
    f = 2 * 7.292e-5 * math.sin(math.radians(lat))
    u, v = -9.81 / f * dzdy, 9.81 / f * dzdx
    speed = math.hypot(u, v) * 3.6
    direction = (math.degrees(math.atan2(-u, -v)) + 360) % 360
    return direction, speed


def centres(p, kind, min_sep=10.0):
    """H / L centres of the (smooth) pressure field on the coarse grid."""
    from scipy.ndimage import maximum_filter, minimum_filter
    filt = minimum_filter if kind == "L" else maximum_filter
    ext = filt(p, size=5, mode="nearest") == p
    found = []
    for y, x in zip(*np.where(ext)):
        if y in (0, len(LATS) - 1) or x in (0, len(LONS) - 1):
            continue  # skip edges: centre is probably outside the map
        ring = p[max(0, y - 3):y + 4, max(0, x - 3):x + 4]
        prom = (ring.mean() - p[y, x]) if kind == "L" else (p[y, x] - ring.mean())
        if prom < 1.5:
            continue
        if kind == "L" and p[y, x] > 1022 or kind == "H" and p[y, x] < 1012:
            continue
        found.append((float(p[y, x]), LATS[y], LONS[x]))
    found.sort(key=lambda c: c[0], reverse=(kind == "H"))
    keep = []
    for c in found:
        if all(math.hypot(c[1] - k[1], c[2] - k[2]) >= min_sep for k in keep):
            keep.append(c)
    return keep


def trough_ridge(z):
    """Longitude of the main trough and ridge in the mid-latitudes (40–60 °N)."""
    band = [i for i, a in enumerate(LATS) if 40 <= a <= 60]
    zz = z[band].mean(axis=0)
    anom = zz - zz.mean()
    lons = np.array(LONS)
    sel = (lons >= -20) & (lons <= 30)
    lt = lons[sel][np.argmin(anom[sel])]
    lr = lons[sel][np.argmax(anom[sel])]
    return (float(lt), float(anom[sel].min())), (float(lr), float(anom[sel].max()))


def explain(z, zsd, p, pr, pattern):
    lines = []
    direction, speed = upper_flow(z)
    lines.append(_("Upper-level steering flow over the Alps from the {dir} at about {kmh} km/h (5500 m).",
                   dir=i18n.aspect(compass(direction)), kmh=f"{speed:.0f}"))
    (lt, at), (lr, ar) = trough_ridge(z)
    if at < -40 and ar > 40:
        lines.append(_("Trough near {a}, ridge near {b}.", a=place(50, lt), b=place(48, lr)))
    lows, highs = centres(p, "L"), centres(p, "H")
    surf = []
    if lows:
        surf.append(_("low {hpa} hPa over {where}", hpa=f"{lows[0][0]:.0f}", where=place(lows[0][1], lows[0][2])))
    near = [c for c in lows[1:] if math.hypot(c[1] - DAVOS[0], c[2] - DAVOS[1]) < 8]
    if near:
        surf.append(_("a second low {hpa} hPa over {where}", hpa=f"{near[0][0]:.0f}", where=place(near[0][1], near[0][2])))
    if highs:
        surf.append(_("high {hpa} hPa over {where}", hpa=f"{highs[0][0]:.0f}", where=place(highs[0][1], highs[0][2])))
    if surf:
        lines.append(_("At the surface: {list}.", list=", ".join(surf)))
    pd = bilinear(pr, *DAVOS)
    if pd >= 0.5:
        lines.append(_("Precipitation over Davos in the 12 hours before: about {mm} mm on average.", mm=f"{pd:.0f}"))
    sd = bilinear(zsd, *DAVOS)
    if pattern:
        info = PATTERNS[pattern["dominant"]]
        lines.append("→ " + _("{label} ({share} of members that day).", label=_(info['label']),
                                      share=f"{pattern['confidence']:.0%}") + " " + _(info['meaning']))
    lines.append(_("Models agree well on the pattern.") if sd < 30 else
                 _("Some uncertainty in the pattern.") if sd < 60 else
                 _("Large uncertainty: treat this map as one possible scenario."))
    return lines, {"lows": lows, "highs": highs}


# ---------------------------------------------------------------- drawing

def draw(path, z, zsd, p, pr, marks):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    from scipy.ndimage import zoom

    geo = json.loads((Path(__file__).parent / "geo.json").read_text())
    k = 4
    lon_f = np.linspace(LONS[0], LONS[-1], (len(LONS) - 1) * k + 1)
    lat_f = np.linspace(LATS[0], LATS[-1], (len(LATS) - 1) * k + 1)

    def up(a, order=3):
        r = zoom(a, k, order=order)
        return r[:len(lat_f), :len(lon_f)]

    zf, pf, sf = up(z / 10.0), up(p), up(zsd, 1)
    rf = np.clip(up(pr, 1), 0, None)

    aspect = (LONS[-1] - LONS[0]) * math.cos(math.radians(50)) / (LATS[-1] - LATS[0])
    fig = plt.figure(figsize=(9.6, 9.6 / aspect), dpi=110)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(LONS[0], LONS[-1])
    ax.set_ylim(LATS[0], LATS[-1])
    ax.set_aspect(1 / math.cos(math.radians(50)), adjustable="box")
    ax.axis("off")

    # 500 hPa height: pastel blue (trough, cold) to red (ridge, warm)
    levels = np.arange(500, 604, 4)
    ax.contourf(lon_f, lat_f, zf, levels=levels, cmap="RdYlBu_r", alpha=0.5, extend="both")
    cs5 = ax.contour(lon_f, lat_f, zf, levels=np.arange(500, 604, 8), colors="#3b4a6b",
                     linewidths=0.5, alpha=0.5)
    ax.clabel(cs5, fmt="%d", fontsize=6, colors="#3b4a6b")

    # precipitation, 12 h
    pcols = ["#a8e6a1", "#4cc46a", "#1d9a8a", "#2563c9", "#6b2fbf", "#b0127c"]
    ax.contourf(lon_f, lat_f, rf, levels=[2, 4, 8, 15, 25, 50, 500],
                colors=pcols, alpha=0.7)

    # uncertainty: stipple where 500 hPa spread is large
    # (relative to the map's typical spread, which grows with lead time)
    thr = max(60.0, 1.4 * float(np.nanmedian(sf)))
    if np.nanmax(sf) > thr:
        plt.rcParams["hatch.color"] = "#4a4a4a"
        ax.contourf(lon_f, lat_f, sf, levels=[thr, 9999], colors="none", hatches=[".."])

    for ln in geo["coast"]:
        a = np.array(ln)
        ax.plot(a[:, 0], a[:, 1], color="#24324c", lw=0.7)
    for ln in geo["borders"]:
        a = np.array(ln)
        ax.plot(a[:, 0], a[:, 1], color="#24324c", lw=0.35, alpha=0.6)

    # isobars
    cs = ax.contour(lon_f, lat_f, pf, levels=np.arange(940, 1060, 4), colors="black", linewidths=0.9)
    ax.clabel(cs, fmt="%d", fontsize=7)

    for kind, color in (("lows", "#c8102e"), ("highs", "#1f4fb5")):
        for val, la, lo in marks[kind][:5]:
            ax.text(lo, la, "L" if kind == "lows" else "H", color=color, fontsize=20,
                    fontweight="bold", ha="center", va="center")
            ax.text(lo, la - 1.3, f"{val:.0f}", color=color, fontsize=8, ha="center", va="top",
                    fontweight="bold")

    ax.plot(DAVOS[1], DAVOS[0], marker="*", ms=14, color="#e0115f", mec="white", mew=1.2)
    ax.text(DAVOS[1] + 0.8, DAVOS[0] + 0.5, "Davos", fontsize=9, fontweight="bold", color="#e0115f")

    fig.savefig(path, format="webp", pil_kwargs={"quality": 82})
    plt.close(fig)


# ---------------------------------------------------------------- entry

def build(out_dir, pattern_by_day, days):
    """Draw the maps into out_dir/maps/ and return frame metadata for the report."""
    times, arr = to_arrays(fetch_grid())
    z, p, pr = arr["geopotential_height_500hPa"], arr["pressure_msl"], arr["precipitation"]
    zm, zsd, pm = np.nanmean(z, axis=0), np.nanstd(z, axis=0), np.nanmean(p, axis=0)
    prm = np.nanmean(pr, axis=0)
    now = datetime.now(timezone.utc)
    mdir = Path(out_dir) / "maps"
    mdir.mkdir(parents=True, exist_ok=True)
    for old in mdir.glob("*.webp"):
        old.unlink()

    frames = []
    for i, t in enumerate(times):
        if t.hour not in (0, 12) or t < now - timedelta(hours=6) or t > now + timedelta(hours=HOURS):
            continue
        if not np.isfinite(zm[i]).all() or not np.isfinite(pm[i]).all():
            continue
        r12 = prm[i] + (prm[i - 1] if i else 0)
        r12 = np.nan_to_num(r12)
        local = t.astimezone(TZ)
        di = days.index(local.date()) if local.date() in days else None
        pat = pattern_by_day[di] if di is not None and di < len(pattern_by_day) else None
        text = {}
        for lang in i18n.LANGS:
            i18n.set_lang(lang)
            text[lang], marks = explain(zm[i], zsd[i], pm[i], r12, pat)
        i18n.set_lang("en")
        name = f"map_{t:%Y%m%d%H}.webp"
        draw(mdir / name, zm[i], zsd[i], pm[i], r12, marks)
        frames.append({"src": f"maps/{name}", "time": local.isoformat(), "label": f"{local:%a %d %b, %H:%M}",
                       "lead": int(round((t - now).total_seconds() / 3600)),
                       "text": text,
                       "pattern": pat["dominant"] if pat else None})
    (mdir / "frames.json").write_text(json.dumps(frames))
    return frames


def previous(out_dir, base_url):
    """Fallback when the map data cannot be fetched: reuse the maps of the last
    published update (still-future frames only), downloaded from the live site."""
    import urllib.request
    if not base_url:
        return []
    base_url = base_url.rstrip("/") + "/"
    with urllib.request.urlopen(base_url + "maps/frames.json", timeout=30) as r:
        frames = json.loads(r.read())
    now = datetime.now(timezone.utc)
    mdir = Path(out_dir) / "maps"
    mdir.mkdir(parents=True, exist_ok=True)
    keep = []
    for f in frames:
        stamp = re.search(r"map_(\d{10})", f["src"])
        if not stamp:
            continue
        t = datetime.strptime(stamp.group(1), "%Y%m%d%H").replace(tzinfo=timezone.utc)
        if t < now - timedelta(hours=6):
            continue
        with urllib.request.urlopen(base_url + f["src"], timeout=30) as r:
            (mdir / Path(f["src"]).name).write_bytes(r.read())
        f["lead"] = int(round((t - now).total_seconds() / 3600))
        if isinstance(f["text"], list):          # frames.json from before the German page
            f["text"] = {"en": f["text"]}
        f["stale"] = True
        keep.append(f)
    (mdir / "frames.json").write_text(json.dumps(keep))
    return keep


def localize(frames, lang):
    """The frames as the page in one language needs them: label and text in that language."""
    out = []
    for f in frames or []:
        text = f["text"]
        if isinstance(text, dict):
            text = text.get(lang) or text.get("en") or []
        text = list(text)
        if f.get("stale"):
            text.append(_("(Map from the previous update: fresh map data was not available this time.)"))
        g = dict(f, text=text)
        when = f.get("time")
        if not when:
            stamp = re.search(r"map_(\d{10})", f.get("src", ""))
            if stamp:
                when = datetime.strptime(stamp.group(1), "%Y%m%d%H").replace(tzinfo=timezone.utc).astimezone(TZ).isoformat()
        if when:
            g["label"] = i18n.fd(datetime.fromisoformat(when), "%a %d %b, %H:%M")
        out.append(g)
    return out
