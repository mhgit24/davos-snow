"""HTTP fetching with retries and a small on-disk cache."""

import hashlib
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import config

CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "cache"
USER_AGENT = "davos-snowcast/0.1 (personal snow forecast)"
LAST_FROM_CACHE = False  # whether the last get_json call was served from the cache


def get_json(url, params=None, max_age_s=3 * 3600, retries=3, post=False):
    """Fetch a JSON document (GET, or POST for long parameter lists).
    Reuses a cached copy younger than max_age_s."""
    full = url + ("?" + urllib.parse.urlencode(params, safe=",") if params else "")
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache = CACHE_DIR / (hashlib.sha1(full.encode()).hexdigest()[:16] + ".json")
    global LAST_FROM_CACHE
    LAST_FROM_CACHE = False
    if cache.exists() and time.time() - cache.stat().st_mtime < max_age_s:
        LAST_FROM_CACHE = True
        return json.loads(cache.read_text())

    err = None
    for attempt in range(retries):
        try:
            if post:
                body = urllib.parse.urlencode(params, safe=",").encode()
                req = urllib.request.Request(url, data=body, headers={"User-Agent": USER_AGENT})
            else:
                req = urllib.request.Request(full, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read())
            if isinstance(data, dict) and data.get("error"):
                raise RuntimeError(data.get("reason", "API error"))
            cache.write_text(json.dumps(data))
            return data
        except Exception as e:  # network errors, HTTP errors, API errors
            err = e
            # Open-Meteo limits calls per minute; wait that out on retry
            time.sleep(70 if "429" in str(e) or "limit" in str(e).lower() else 2 * (attempt + 1))
    # fall back to a stale cache rather than failing the whole run
    if cache.exists():
        return json.loads(cache.read_text())
    raise RuntimeError(f"fetch failed: {full[:120]}: {err}")


def fetch_ensemble(model_id):
    """All forecast points for one ensemble model, as a list (one entry per point)."""
    pts = config.POINTS
    params = {
        "latitude": ",".join(str(p["lat"]) for p in pts),
        "longitude": ",".join(str(p["lon"]) for p in pts),
        "elevation": ",".join(str(p["elev"]) for p in pts),
        "hourly": ",".join(config.HOURLY_VARS),
        "models": model_id,
        "forecast_days": config.FORECAST_DAYS,
        "timezone": config.TIMEZONE,
    }
    data = get_json(config.ENSEMBLE_URL, params)
    return data if isinstance(data, list) else [data]


def fetch_bulletin(lang="en"):
    return get_json(config.SLF_BULLETIN_URL_LANG.format(lang=lang), max_age_s=1800)
