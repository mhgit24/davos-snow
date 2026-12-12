"""Avalanche side: the official SLF bulletin, plus forecast-based indicators.

The SLF bulletin (the same one the White Risk app shows) is the authority.
The indicators below only say how much the coming weather will load or stress
the snowpack; they are not a danger level.
"""

import html
import re
from datetime import datetime, timezone

import numpy as np

from . import config
from .i18n import _, aspect, aspects

LEVELS = {"low": 1, "moderate": 2, "considerable": 3, "high": 4, "very_high": 5}
LEVEL_NAMES = {1: "Low", 2: "Moderate", 3: "Considerable", 4: "High", 5: "Very high"}
LEVEL_COLORS = {1: "#ccff66", 2: "#ffff00", 3: "#ff9900", 4: "#ff0000", 5: "#a50000"}
SUBDIV = {"minus": "−", "neutral": "=", "plus": "+"}
PROBLEMS = {
    "new_snow": "New snow",
    "wind_slab": "Wind slab",
    "persistent_weak_layers": "Persistent weak layers",
    "wet_snow": "Wet snow",
    "gliding_snow": "Gliding snow",
    "favourable_situation": "Favourable situation",
    "no_distinct_avalanche_problem": "No distinct problem",
}
ASPECTS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]


def plain(text):
    """SLF comments are HTML fragments; reduce to plain text lines."""
    if not text:
        return ""
    t = re.sub(r"<br\s*/?>|</li>|</h\d>|</p>", "\n", text)
    t = re.sub(r"<li>", "• ", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = html.unescape(t)
    return "\n".join(line.strip() for line in t.splitlines() if line.strip())


# ---------------------------------------------------------------- bulletin

def parse_bulletin(data):
    now = datetime.now(timezone.utc)
    regions = {}
    for b in data.get("bulletins", []):
        ids = [r["regionID"] for r in b.get("regions", [])]
        hit = [i for i in ids if i in config.SLF_REGIONS]
        if not hit:
            continue
        start = datetime.fromisoformat(b["validTime"]["startTime"].replace("Z", "+00:00"))
        end = datetime.fromisoformat(b["validTime"]["endTime"].replace("Z", "+00:00"))
        ratings = []
        for r in b.get("dangerRatings", []):
            lv = LEVELS.get(r.get("mainValue"))
            if lv:
                sub = r.get("customData", {}).get("CH", {}).get("subdivision", "")
                ratings.append({"level": lv, "sub": SUBDIV.get(sub, ""),
                                "period": r.get("validTimePeriod", "all_day")})
        problems = []
        for p in b.get("avalancheProblems", []):
            el = p.get("elevation", {})
            problems.append({
                "type": _(PROBLEMS.get(p.get("problemType"), p.get("problemType", ""))),
                "raw_type": p.get("problemType"),
                "aspects": p.get("aspects", []),
                "lower": el.get("lowerBound"),
                "upper": el.get("upperBound"),
                "core": p.get("customData", {}).get("CH", {}).get("coreZoneText", ""),
                "comment": plain(p.get("comment")),
                "level": LEVELS.get(p.get("dangerRatingValue")),
            })
        observed = []
        for w in b.get("customData", {}).get("CH", {}).get("weather", []):
            for ns in w.get("newSnow", []):
                observed.append({"start": w["period"]["start"], "end": w["period"]["end"],
                                 "elev": ns.get("elevationM"), "cm": ns.get("snowCm")})
        info = {
            "id": b["bulletinID"],
            "start": start, "end": end,
            "current": start <= now < end,
            "published": b.get("publicationTime"),
            "next_update": b.get("nextUpdate"),
            "ratings": ratings,
            "max_level": max((r["level"] for r in ratings), default=None),
            "problems": problems,
            "snowpack": plain((b.get("snowpackStructure") or {}).get("comment")),
            "tendency": " ".join(plain(t.get("comment")) for t in (b.get("tendency") or [])),
            "weather_review": plain((b.get("weatherReview") or {}).get("comment")),
            "weather_forecast": plain((b.get("weatherForecast") or {}).get("comment")),
            "observed_new_snow": observed,
        }
        for i in hit:
            regions.setdefault(i, []).append(info)
    out = {}
    for rid, bs in regions.items():
        bs.sort(key=lambda x: (not x["current"], x["start"]))
        out[rid] = {"name": _(config.SLF_REGIONS[rid]), "bulletin": bs[0], "others": bs[1:]}
    return out


# ---------------------------------------------------------------- indicators

def lee_aspects(wind_from):
    """Slopes loaded by wind: those facing away from the wind (±67.5°)."""
    lee = (wind_from + 180) % 360
    res = []
    for i, a in enumerate(ASPECTS):
        diff = abs((i * 45 - lee + 180) % 360 - 180)
        if diff <= 67.5:
            res.append(a)
    return res


def compass(deg):
    return ASPECTS[int((deg % 360) / 45 + 0.5) % 8]


def indicators(fc, patterns, bulletin_regions):
    """Per forecast day, at the summit point: what the weather does to the snowpack."""
    days = fc["days"]
    per = fc["per"]
    weights = {m["id"]: m["weight"] for m in config.MODELS}
    summit = fc["points"][config.SUMMIT]
    village = fc["points"][config.VILLAGE]
    weak_layers = any(p["raw_type"] == "persistent_weak_layers"
                      for r in bulletin_regions.values() for p in r["bulletin"]["problems"])

    from .snow import pooled_stats
    out = []
    for d in range(len(days)):
        # 3-day new snow per member (days d-2..d), pooled across models
        samples = []
        for (m, pid), v in per.items():
            if pid != config.SUMMIT:
                continue
            win = v["snow_d"][:, max(0, d - 2):d + 1]
            if np.isfinite(win).all(axis=0).any() and np.isfinite(win[:, -1]).any():
                samples.append((np.nansum(win, axis=1), weights[m]))
        hn3 = pooled_stats(samples)
        today = summit["daily"][d]
        pat = patterns[d] if d < len(patterns) else None
        wind = pat["wind_avg_p50"] if pat else None
        wdir = pat["wind_dir"] if pat else None
        tmin = summit["tmin"][d]
        tmax = summit["tmax"][d]
        tmax_prev = summit["tmax"][d - 1] if d else None
        rain = village["rain"][d]

        unfav = []
        if wind is not None and wind >= 45:
            unfav.append(_("strong wind"))
        if tmin is not None and tmax is not None and (tmin + tmax) / 2 <= -8:
            unfav.append(_("cold (slow settling)"))
        if weak_layers and d <= 2:
            unfav.append(_("weak old snowpack (per SLF)"))
        crit = {0: 30, 1: 20}.get(len(unfav), 10)

        flags, score = [], 0
        if hn3:
            if hn3["p50"] >= crit:
                flags.append(("critical", _("3-day new snow ~{cm} cm reaches the critical amount "
                                            "({crit}+ cm under these conditions)", cm=f"{hn3['p50']:.0f}", crit=crit)))
                score += 2
            elif hn3["p90"] >= crit:
                flags.append(("watch", _("3-day new snow could reach the critical amount ({crit}+ cm) "
                                         "in wetter scenarios (p90 {cm} cm)", crit=crit, cm=f"{hn3['p90']:.0f}")))
                score += 1
        recent_snow = hn3["p50"] if hn3 else 0
        if wind is not None and wdir is not None and wind >= 30 and (recent_snow >= 5 or d < 2):
            strong = wind >= 50
            flags.append(("critical" if strong else "watch",
                          _("Strong {dir} wind at ridge level (~{kmh} km/h average): fresh wind slabs likely on {lee} slopes"
                            if strong else
                            "Moderate {dir} wind at ridge level (~{kmh} km/h average): fresh wind slabs likely on {lee} slopes",
                            dir=aspect(compass(wdir)), kmh=f"{wind:.0f}", lee=aspects(lee_aspects(wdir)))))
            score += 2 if strong else 1
        if tmax is not None and (tmax > 0 or (tmax_prev is not None and tmax >= -3 and tmax - tmax_prev >= 5)):
            big = recent_snow >= 20
            flags.append(("critical" if big else "watch",
                          _("Warming at {elev} m (max {t} °C): first warm-up after fresh snow, natural releases possible"
                            if big else "Warming at {elev} m (max {t} °C): moist snow, loose wet slides on sunny slopes",
                            elev=summit['meta']['elev'], t=f"{tmax:+.0f}")))
            score += 2 if big else 1
        if rain is not None and rain >= 3:
            heavy = rain >= 10
            flags.append(("critical" if heavy else "watch",
                          _("Rain on snow at {elev} m (~{mm} mm): wet-snow and glide avalanches below the snow line",
                            elev=village['meta']['elev'], mm=f"{rain:.0f}")))
            score += 2 if heavy else 1

        level = "low" if score <= 1 else "elevated" if score <= 3 else "high"
        out.append({"hn3": hn3, "crit": crit, "unfav": unfav, "flags": flags,
                    "score": score, "level": level, "wind": wind, "wind_dir": wdir,
                    "today": today})
    return out
