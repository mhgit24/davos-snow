"""Turn ensemble precipitation + temperature into new-snow probabilities."""

import re
from datetime import datetime, timedelta

import numpy as np

from . import config


# ---------------------------------------------------------------- parsing

def parse_point(entry):
    """One Open-Meteo point entry -> (times, {var: array[members, hours]})."""
    h = entry["hourly"]
    times = [datetime.fromisoformat(t) for t in h["time"]]
    out = {}
    for var in config.HOURLY_VARS:
        cols = {}
        for key, vals in h.items():
            if key != var and not key.startswith(var + "_"):
                continue
            m = re.match(r"_member(\d+)", key[len(var):])
            member = int(m.group(1)) if m else 0
            cols[member] = np.array([np.nan if v is None else v for v in vals], float)
        if cols:
            arr = np.vstack([cols[k] for k in sorted(cols)])
            if np.isfinite(arr).any():
                out[var] = arr
    return times, out


# ---------------------------------------------------------------- physics

def snow_fraction(t):
    """Share of precipitation falling as snow. All snow at or below 0 °C,
    all rain at or above +2 °C, linear in between (the usual 2 m temperature
    rule; a wet-bulb version would need humidity)."""
    return np.clip((2.0 - t) / 2.0, 0.0, 1.0)


def new_snow_density(t):
    """Fresh-snow density in kg/m³ from air temperature
    (Hedström & Pomeroy 1998): ~120 at 0 °C, ~70 at −10 °C."""
    t = np.minimum(t, 0.0)
    return 67.9 + 51.3 * np.exp(t / 2.6)


def hourly_snow_cm(precip_mm, temp_c):
    """New snow depth (cm, unsettled) for each hour."""
    rho = new_snow_density(temp_c)
    return precip_mm * snow_fraction(temp_c) * 100.0 / rho


# ---------------------------------------------------------------- aggregation

def day_index(times):
    """Each value is the total over the previous hour, so it belongs to the
    calendar day of (timestamp − 1 h)."""
    keys = [(t - timedelta(hours=1)).date() for t in times]
    # drop days with less than 12 hours (the partial day before the first step)
    days = sorted(k for k in set(keys) if keys.count(k) >= 12)
    keys = [k if k in days else None for k in keys]
    return days, np.array([days.index(k) if k else -1 for k in keys])


def daily_sum(arr, idx, ndays, min_cover=0.9):
    """Sum hourly values per day; NaN if a day is less than min_cover complete."""
    out = np.full((arr.shape[0], ndays), np.nan)
    for d in range(ndays):
        sel = arr[:, idx == d]
        if sel.shape[1] == 0:
            continue
        cover = np.isfinite(sel).mean(axis=1)
        s = np.nansum(sel, axis=1)
        s[cover < min_cover] = np.nan
        out[:, d] = s
    return out


def weighted_quantile(values, weights, qs):
    order = np.argsort(values)
    v, w = values[order], weights[order]
    cw = np.cumsum(w) - 0.5 * w
    cw /= w.sum()
    return [float(np.interp(q, cw, v)) for q in qs]


def pooled_stats(samples):
    """samples: list of (values[members], model_weight). Each model gets its
    weight spread across its members, so a 51-member model does not drown out
    an 11-member one."""
    vals, wts = [], []
    for v, w in samples:
        v = v[np.isfinite(v)]
        if len(v) == 0:
            continue
        vals.append(v)
        wts.append(np.full(len(v), w / len(v)))
    if not vals:
        return None
    v, w = np.concatenate(vals), np.concatenate(wts)
    p10, p25, p50, p75, p90 = weighted_quantile(v, w, [0.1, 0.25, 0.5, 0.75, 0.9])
    probs = {th: float(w[v >= th].sum() / w.sum()) for th in config.THRESHOLDS}
    return {"p10": p10, "p25": p25, "p50": p50, "p75": p75, "p90": p90,
            "prob": probs, "n_models": len(vals)}


# ---------------------------------------------------------------- main entry

def build(raw):
    """raw: {model_id: [point entries]} -> forecast dict used by the report."""
    weights = {m["id"]: m["weight"] for m in config.MODELS}
    # per model, per point: daily snow per member, daily rain, hourly temps
    per = {}
    days = None
    for mid, entries in raw.items():
        for p, entry in zip(config.POINTS, entries):
            times, v = parse_point(entry)
            if "precipitation" not in v or "temperature_2m" not in v:
                continue
            ds, idx = day_index(times)
            if days is None:
                days = ds
            n = min(v["precipitation"].shape[0], v["temperature_2m"].shape[0])
            pr, t = v["precipitation"][:n], v["temperature_2m"][:n]
            snow_h = hourly_snow_cm(pr, t)
            snow_h[~np.isfinite(pr) | ~np.isfinite(t)] = np.nan
            rain_h = pr * (1 - snow_fraction(t))
            per[(mid, p["id"])] = {
                "times": times, "idx": idx, "temp": t, "precip": pr,
                "snow_h": snow_h,
                "snow_d": daily_sum(snow_h, idx, len(ds)),
                "rain_d": daily_sum(rain_h, idx, len(ds)),
                "precip_d": daily_sum(pr, idx, len(ds)),
                "tmax_d": daily_agg(t, idx, len(ds), np.nanmax),
                "tmin_d": daily_agg(t, idx, len(ds), np.nanmin),
            }
    if days is None:
        raise RuntimeError("no usable ensemble data")
    days = [d for d in days][:config.FORECAST_DAYS]
    nd = len(days)

    points = {}
    for p in config.POINTS:
        daily, model_medians = [], {}
        for d in range(nd):
            samples = [(per[(m, p["id"])]["snow_d"][:, d], weights[m])
                       for m in raw if (m, p["id"]) in per]
            daily.append(pooled_stats(samples))
        for m in raw:
            if (m, p["id"]) in per:
                sd = per[(m, p["id"])]["snow_d"]
                model_medians[m] = [None if not np.isfinite(sd[:, d]).any()
                                    else float(np.nanmedian(sd[:, d])) for d in range(nd)]
        windows = {}
        for label, n in (("72h", 3), ("7d", 7), ("15d", 15)):
            samples = []
            for m in raw:
                if (m, p["id"]) not in per:
                    continue
                sd = per[(m, p["id"])]["snow_d"][:, :n]
                if sd.shape[1] < n:
                    continue
                tot = sd.sum(axis=1)  # NaN if any day missing -> model excluded
                samples.append((tot, weights[m]))
            windows[label] = pooled_stats(samples)
        tmax = blend_daily(per, raw, p["id"], "tmax_d", nd, np.nanmedian)
        tmin = blend_daily(per, raw, p["id"], "tmin_d", nd, np.nanmedian)
        rain = blend_daily(per, raw, p["id"], "rain_d", nd, np.nanmedian)
        points[p["id"]] = {"meta": p, "daily": daily, "windows": windows,
                           "model_medians": model_medians,
                           "tmax": tmax, "tmin": tmin, "rain": rain}

    return {"days": days, "points": points, "per": per,
            "snowline": snowline(per, raw, nd)}


def daily_agg(arr, idx, ndays, fn):
    out = np.full((arr.shape[0], ndays), np.nan)
    for d in range(ndays):
        sel = arr[:, idx == d]
        if sel.shape[1] and np.isfinite(sel).any():
            with np.errstate(all="ignore"):
                out[:, d] = fn(sel, axis=1)
    return out


def blend_daily(per, raw, pid, key, nd, fn):
    """Median over all members of all models for a daily quantity."""
    res = []
    for d in range(nd):
        vals = [per[(m, pid)][key][:, d] for m in raw if (m, pid) in per]
        v = np.concatenate(vals) if vals else np.array([])
        v = v[np.isfinite(v)]
        res.append(float(fn(v)) if len(v) else None)
    return res


def snowline(per, raw, nd):
    """Daily snowfall limit estimate: height where the ensemble-median
    temperature reaches +1 °C, from a linear fit across the forecast points,
    taken during hours with precipitation (fallback: whole day)."""
    elevs = np.array([p["elev"] for p in config.POINTS], float)
    out = []
    for d in range(nd):
        lines = []
        for m in raw:
            keys = [(m, p["id"]) for p in config.POINTS]
            if not all(k in per for k in keys):
                continue
            idx = per[keys[0]]["idx"]
            if not (idx == d).any():
                continue
            with np.errstate(all="ignore"), __import__("warnings").catch_warnings():
                __import__("warnings").simplefilter("ignore")
                t = np.stack([np.nanmedian(per[k]["temp"][:, idx == d], axis=0) for k in keys])
                pr = np.nanmedian(per[keys[-1]]["precip"][:, idx == d], axis=0)
            ok = np.isfinite(t).all(axis=0) & np.isfinite(pr)
            if not ok.any():
                continue
            t, pr = t[:, ok], pr[ok]
            wet = pr > 0.1
            cols = np.where(wet)[0] if wet.any() else np.arange(t.shape[1])
            for c in cols:
                slope, icpt = np.polyfit(elevs, t[:, c], 1)
                if slope < 0:
                    lines.append((1.0 - icpt) / slope)
        if lines:
            lines = np.clip(lines, 0, 4500)
            out.append({"p25": float(np.percentile(lines, 25)),
                        "p50": float(np.median(lines)),
                        "p75": float(np.percentile(lines, 75))})
        else:
            out.append(None)
    return out
