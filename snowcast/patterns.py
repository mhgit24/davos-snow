"""Classify the large-scale flow over Davos for each forecast day.

Uses each ensemble member's 700 hPa wind (about 3000 m, i.e. the flow that
actually hits the ridges) and 500 hPa height, from the ECMWF ensembles.
"""

import numpy as np

from . import config

PATTERNS = {
    "nordstau": {
        "label": "Nordstau (NW–N flow)",
        "color": "#1f6fb2",
        "meaning": "Moist air pushed against the northern Alps. Davos Klosters "
                   "sits on the favoured side: the classic big-snow setup, "
                   "Klosters and Parsenn usually get the most.",
    },
    "west": {
        "label": "Westerly flow",
        "color": "#5aa0c8",
        "meaning": "Fronts from the Atlantic. Often windy, with a snow line that "
                   "can jump up and down. Moderate amounts, strong wind drift.",
    },
    "south": {
        "label": "Southern flow (Südstau)",
        "color": "#c9752b",
        "meaning": "Moisture piles up on the south side of the Alps. Davos gets "
                   "spill-over at best; the Engadin and Ticino get the bulk.",
    },
    "foehn": {
        "label": "South föhn",
        "color": "#c7392a",
        "meaning": "Dry, warm downslope wind on the north side. Little or no snow, "
                   "strong wind on ridges, wind-packed and drifted snow.",
    },
    "east": {
        "label": "East / northeast flow",
        "color": "#7b6fb0",
        "meaning": "Usually cold and dry continental air. Rarely much snow here.",
    },
    "high": {
        "label": "High pressure",
        "color": "#e0b22e",
        "meaning": "Settled and sunny, cold nights, inversions in the valleys. "
                   "No new snow; snow surface changes (faceting, surface hoar).",
    },
    "flat": {
        "label": "Weak gradient",
        "color": "#9aa3a8",
        "meaning": "No strong steering flow. Mostly local showers or nothing.",
    },
}


def classify(speed, direction, z500, precip):
    """Classify one member-day. speed km/h, direction ° (from), z500 m, precip mm."""
    if not all(np.isfinite([speed, direction, z500])):
        return None
    if speed < 18:
        return "high" if z500 >= 5650 else "flat"
    d = direction % 360
    if d >= 290 or d < 30:
        return "nordstau"
    if 230 <= d < 290:
        return "west"
    if 150 <= d < 230:
        return "south" if precip >= 2 else "foehn"
    return "east"


def build(raw, days):
    """Return per day: {pattern: share of members}, dominant pattern, mean wind."""
    nd = len(days)
    summit = [p["id"] for p in config.POINTS].index(config.SUMMIT)
    counts = [dict() for _ in range(nd)]
    winds = [[] for _ in range(nd)]
    z500s = [[] for _ in range(nd)]

    from .snow import parse_point, day_index
    for mid in config.PATTERN_MODELS:
        if mid not in raw:
            continue
        times, v = parse_point(raw[mid][summit])
        need = ("wind_speed_700hPa", "wind_direction_700hPa",
                "geopotential_height_500hPa", "precipitation")
        if not all(k in v for k in need):
            continue
        _, idx = day_index(times)
        spd, dirn = v["wind_speed_700hPa"], v["wind_direction_700hPa"]
        # vector mean of wind over each day
        u = -spd * np.sin(np.radians(dirn))
        w = -spd * np.cos(np.radians(dirn))
        n = min(len(x) for x in (u, w, v["geopotential_height_500hPa"], v["precipitation"]))
        for d in range(nd):
            sel = idx == d
            if not sel.any():
                continue
            for m in range(n):
                um, vm = np.nanmean(u[m, sel]), np.nanmean(w[m, sel])
                sp = float(np.hypot(um, vm))
                di = float((np.degrees(np.arctan2(-um, -vm)) + 360) % 360)
                z = float(np.nanmean(v["geopotential_height_500hPa"][m, sel]))
                pr = float(np.nansum(v["precipitation"][m, sel]))
                c = classify(sp, di, z, pr)
                if c is None:
                    continue
                counts[d][c] = counts[d].get(c, 0) + 1
                winds[d].append((um, vm, float(np.nanmax(spd[m, sel])), float(np.nanmean(spd[m, sel]))))
                z500s[d].append(z)

    out = []
    for d in range(nd):
        tot = sum(counts[d].values())
        if not tot:
            out.append(None)
            continue
        shares = {k: c / tot for k, c in sorted(counts[d].items(), key=lambda kv: -kv[1])}
        um = np.mean([x[0] for x in winds[d]])
        vm = np.mean([x[1] for x in winds[d]])
        out.append({
            "shares": shares,
            "dominant": next(iter(shares)),
            "confidence": next(iter(shares.values())),
            "wind_dir": float((np.degrees(np.arctan2(-um, -vm)) + 360) % 360),
            "wind_mean": float(np.hypot(um, vm)),
            "wind_max_p50": float(np.median([x[2] for x in winds[d]])),
            "wind_avg_p50": float(np.median([x[3] for x in winds[d]])),
            "z500": float(np.median(z500s[d])),
            "members": tot,
        })
    return out
