"""'What would make it safer': calming checklist, weak-layer status, red flags,
and signals of improvement. Uses only data the page already computes.

An interpretation aid, not an official SLF product.
"""

import re
from datetime import date, timedelta
from html import escape as e

from . import config
from .patterns import PATTERNS

G, A, R = "g", "a", "r"
MARK = {G: "<svg viewBox='0 0 24 24' width=14 height=14 fill=none stroke=currentColor stroke-width=3 stroke-linecap=round stroke-linejoin=round aria-hidden=true><path d='M20 6 9 17l-5-5'/></svg>", A: "<svg viewBox='0 0 24 24' width=14 height=14 fill=none stroke=currentColor stroke-width=3 stroke-linecap=round stroke-linejoin=round aria-hidden=true><path d='M12 6v7M12 18h.01'/></svg>", R: "<svg viewBox='0 0 24 24' width=14 height=14 fill=none stroke=currentColor stroke-width=3 stroke-linecap=round stroke-linejoin=round aria-hidden=true><path d='M18 6 6 18M6 6l12 12'/></svg>"}
WORD = {G: "good", A: "watch", R: "bad"}

LOAD_CM = 5          # daily new snow that counts as notable loading
WIND_OK = 30         # ridge wind, km/h
WIND_BAD = 45
SNOWLINE_RAIN = 1800  # rain on the snowpack above this snow line
SETTLE_DAYS = (2, 4)  # quiet days the new-snow / wind-slab problem needs


def gl(key, text):
    return f"<a class=gl href='#g-{key}'>{e(text)}</a>"


def t2000(fc, d):
    """Max temperature at 2000 m, interpolated between Davos (1560 m) and Jakobshorn (2590 m)."""
    lo, hi = fc["points"]["davos"], fc["points"]["jakobshorn"]
    a, b = lo["tmax"][d], hi["tmax"][d]
    if a is None or b is None:
        return None
    f = (2000 - lo["meta"]["elev"]) / (hi["meta"]["elev"] - lo["meta"]["elev"])
    return a + (b - a) * f


def wet(fc, d):
    """Is there precipitation that day (summit snow or village rain, median)?"""
    s = fc["points"][config.SUMMIT]["daily"][d]
    rain = fc["points"][config.VILLAGE]["rain"][d] or 0
    return (s and s["p50"] >= 1) or rain >= 1


# ---------------------------------------------------------------- A) daily checklist

def checklist(fc, pats, ind, sp, nd=7):
    summit = fc["points"][config.SUMMIT]
    days = fc["days"]
    rows = []
    # quiet-day counter starts from the measured station history before today
    quiet = 0
    if sp and sp.get("days"):
        for r in sp["days"][:-1]:          # all complete days before today
            quiet = 0 if (r.get("hn") or 0) >= LOAD_CM else quiet + 1
    for d in range(min(nd, len(days), len(ind))):
        s = summit["daily"][d]
        if not s:
            break
        i = ind[d]
        items = {}
        # 1. no loading
        hn, hn90 = s["p50"], s["p90"]
        items["load"] = (G if hn < LOAD_CM and hn90 < 10 else A if hn < 10 else R,
                         f"{hn:.0f} cm (up to {hn90:.0f})")
        # 2. 3-day load vs critical amount
        h3, crit = i["hn3"], i["crit"]
        if h3:
            st = G if h3["p90"] < crit else A if h3["p50"] < crit else R
            items["load3"] = (st, f"{h3['p50']:.0f} cm vs {crit} cm critical")
        else:
            items["load3"] = (A, "no data")
        # 3. ridge wind
        w = i["wind"]
        items["wind"] = ((G if w < WIND_OK else A if w < WIND_BAD else R, f"{w:.0f} km/h")
                         if w is not None else (A, "no data"))
        # 4. gentle warming at 2000 m
        t, tp = t2000(fc, d), (t2000(fc, d - 1) if d else None)
        sl = fc["snowline"][d]["p50"] if fc["snowline"][d] else None
        if t is None:
            items["warm"] = (A, "no data")
        elif sl is not None and sl > SNOWLINE_RAIN and wet(fc, d):
            items["warm"] = (R, f"rain up to {sl:.0f} m")
        elif t > 2 or (tp is not None and t - tp > 5):
            items["warm"] = (A, f"{t:+.0f} °C, " + ("fast rise" if tp is not None and t - tp > 5 else "warm"))
        elif -3 <= t <= 0:
            items["warm"] = (G, f"{t:+.0f} °C")
        else:
            items["warm"] = (A, f"{t:+.0f} °C, " + ("cold: settles slowly" if t < -3 else "mild"))
        # 5. quiet-day counter (notable loading = 5+ cm new snow, or wind drift of fresh snow)
        recent = sum((summit["daily"][k]["p50"] if summit["daily"][k] else 0) for k in range(max(0, d - 2), d + 1))
        drift = w is not None and w >= WIND_OK and recent >= LOAD_CM
        loading = hn >= LOAD_CM or drift
        quiet = 0 if loading else quiet + 1
        rows.append({"day": days[d], "items": items, "quiet": quiet, "loading": loading,
                     "why": "new snow" if hn >= LOAD_CM else "wind drift" if drift else ""})
    return rows


# ---------------------------------------------------------------- B) weak-layer status

def weak_status(sp):
    if not sp or not sp.get("weak"):
        return None
    z = sorted(sp["weak"], key=lambda z: (-z["score"], z["depth"]))[0]
    days = sp["days"]
    # the latest two nights: today's night values are complete once the morning has passed
    meas = [r for r in days[-2:] if r.get("grad") is not None]
    grad = sum(r["grad"] for r in meas) / len(meas) if meas else None
    last_load = None
    for i in range(len(days) - 1, -1, -1):
        ev = [k for k, _ in sp["events"][i]]
        if (days[i].get("hn") or 0) >= LOAD_CM or "drift" in ev:
            last_load = date.fromisoformat(days[i]["date"])
            break
    today = date.fromisoformat(days[-1]["date"])
    since = (today - last_load).days if last_load else None
    bdays = (today - date.fromisoformat(z["buried_on"])).days
    weeks = bdays / 7
    out = []
    depth = z["depth"]
    out.append((R if depth < 100 else A if depth < 150 else G, "Depth of the main weak layer",
                f"about {depth:.0f} cm. " + ("Within skier reach: a skier can still trigger it. It is out of reach once it lies "
                                             "deeper than about 1 m under a well-bonded slab."
                                             if depth < 100 else "Deeper than 1 m: harder to trigger, but avalanches that do "
                                             "release there are large. Thin spots (rocks, ridges) remain trigger points.")))
    if grad is None:
        out.append((A, "Temperature gradient in the snowpack", "no recent measurement"))
    else:
        st = R if grad >= 10 else A if grad >= 5 else G
        out.append((st, "Temperature gradient in the snowpack",
                    f"about {grad:.0f} °C/m over the last two nights (measured). "
                    + ("Strong: the facets stay weak or get weaker." if grad >= 10 else
                       "Moderate: little change." if grad >= 5 else
                       "Weak: the grains can slowly round and bond, so the layer gains strength.")))
    if since is not None:
        st = R if since <= 2 else A if since <= 7 else G
        when = ("today" if since == 0 else "yesterday" if since == 1 else f"{since} days ago")
        out.append((st, "Days since the last loading", f"Last loading {when} ({last_load:%a %d %b}). "
                    "Each new load stresses the weak layer again."))
    out.append((A if weeks < 3 else G, "Time since burial",
                (f"{bdays} day{'s' if bdays != 1 else ''}" if bdays < 14 else f"{weeks:.0f} weeks") + ". Persistent weak layers typically need several weeks "
                "of quiet weather and a weak gradient to bond."))
    return {"zone": z, "rows": out}


# ---------------------------------------------------------------- C) red flags

def red_flags(fc, pats, ind, nd=7):
    summit = fc["points"][config.SUMMIT]
    days = fc["days"][:nd]
    n = min(len(days), len(ind))
    p50 = [(summit["daily"][d]["p50"] if summit["daily"][d] else 0) for d in range(n)]
    flags = []
    # new 3-day load above critical (windows starting tomorrow, so the current storm is not counted)
    for d in range(1, n):
        load = sum(p50[d:d + 3])
        end = min(d + 2, n - 1)
        if load >= ind[end]["crit"]:
            flags.append((days[d], f"New 3-day load of about {load:.0f} cm from {days[d]:%a %d %b}, above the "
                          f"critical amount of {ind[end]['crit']} cm"))
            break
    # rain on the snowpack
    for d in range(n):
        sl = fc["snowline"][d]["p50"] if fc["snowline"][d] else None
        if sl is not None and sl > SNOWLINE_RAIN and wet(fc, d):
            flags.append((days[d], f"Snow line around {sl:.0f} m on {days[d]:%a %d %b}: rain on the snowpack below that height"))
            break
    # first dry (likely sunny) day after a storm
    for d in range(1, n):
        before = sum(p50[max(0, d - 3):d])
        if before >= 20 and p50[d] < 1 and not wet(fc, d):
            flags.append((days[d], f"{days[d]:%a %d %b} is the first dry, likely sunny day after {before:.0f} cm of new "
                          "snow: the sun warms the fresh slab and many people go out. Classic accident day."))
            break
    # return of Nordstau
    for d in range(1, min(n, len(pats))):
        p, q = pats[d], pats[d - 1]
        if p and p["dominant"] == "nordstau" and p["confidence"] >= 0.5 and (not q or q["dominant"] != "nordstau"):
            flags.append((days[d], f"Nordstau (NW–N flow) returns on {days[d]:%a %d %b} "
                          f"({p['confidence']:.0%} of members): new snow and wind loading on the weak layer"))
            break
    return flags


# ---------------------------------------------------------------- D) signals

def signals(regions, sp):
    out = []
    b = regions.get("CH-5123", next(iter(regions.values()), None)) if regions else None
    if b:
        raw = {p["raw_type"] for p in b["bulletin"]["problems"]}
        only_pwl = raw and raw <= {"persistent_weak_layers"}
        has_new = raw & {"new_snow", "wind_slab"}
        names = ", ".join(p["type"] for p in b["bulletin"]["problems"]) or "none"
        out.append((G if only_pwl else R if has_new else A,
                    "SLF drops the new-snow / wind-slab problem and lists only persistent weak layers",
                    f"Not yet. Current problems: {names}." if not only_pwl else f"Yes. Current problems: {names}."))
        txt = " ".join([p["comment"] for p in b["bulletin"]["problems"]] +
                       [b["bulletin"].get("tendency", ""), b["bulletin"].get("weather_review", "")]).lower()
        natural = re.search(r"natural (?:avalanche|release)|released naturally|spontaneous", txt)
        out.append((A if natural else G, "No natural avalanches mentioned",
                    "Not yet: the current bulletin still mentions natural avalanches." if natural else
                    "The current bulletin does not mention natural avalanches. (This page has no avalanche "
                    "observation reports; check the SLF bulletin map for observed avalanches.)"))
    else:
        out.append((A, "SLF problem types", "Bulletin not available in this run."))
    if sp and sp.get("days"):
        d = [r for r in sp["days"] if r.get("src") == "station"][-3:]
        if len(d) >= 2 and d[0].get("hs") is not None and d[-1].get("hs") is not None:
            ch = d[-1]["hs"] - d[0]["hs"]
            wmax = max((r.get("wind_max") or 0) for r in d)
            if ch < -1 and wmax < WIND_OK:
                st, txt = G, f"Yes: {ch:+.0f} cm over {len(d)} days with light wind (max {wmax:.0f} km/h). The snowpack is settling."
            elif ch < -1:
                st, txt = A, f"Falling ({ch:+.0f} cm) but with wind up to {wmax:.0f} km/h: partly wind erosion, which builds slabs elsewhere."
            else:
                st, txt = R, f"Not yet: {ch:+.0f} cm over {len(d)} days (still loading)."
            out.append((st, "Station snow depth falling with light wind", txt))
    return out


# ---------------------------------------------------------------- HTML

def dot(st, label=""):
    return f"<span class='sf {st}' title='{WORD[st]}'><b>{MARK[st]}</b>{e(label)}</span>"


def section(fc, pats, ind, regions, sp):
    rows = checklist(fc, pats, ind, sp)
    ws = weak_status(sp)
    flags = red_flags(fc, pats, ind)
    sig = signals(regions, sp)

    if flags:
        banner = ("<div class='flagbox red'><h3>Red flags in the 7-day forecast</h3><ul>"
                  + "".join(f"<li>{e(t)}</li>" for _, t in flags) + "</ul></div>")
    else:
        banner = ("<div class='flagbox ok'><h3>No red flags in the 7-day forecast</h3>"
                  "<p>No new critical load, no rain on the snowpack, no first sunny day after a storm and no return of "
                  "Nordstau expected.</p></div>")

    trs = []
    for r in rows:
        it = r["items"]
        q = r["quiet"]
        qtxt = (f"loading day ({r['why']})" if r["loading"] else
                f"{q} quiet day{'s' if q != 1 else ''}" + (" – new-snow problem settling" if q >= SETTLE_DAYS[0] else ""))
        qst = R if r["loading"] else G if q >= SETTLE_DAYS[0] else A
        trs.append(f"<tr><td data-l=Day><b>{r['day']:%a %d %b}</b></td>"
                   f"<td data-l='No loading'>{dot(*it['load'])}</td>"
                   f"<td data-l='3-day load'>{dot(*it['load3'])}</td>"
                   f"<td data-l='Ridge wind'>{dot(*it['wind'])}</td>"
                   f"<td data-l='Warming'>{dot(*it['warm'])}</td>"
                   f"<td data-l='Quiet days'>{dot(qst, qtxt)}</td></tr>")

    if ws:
        z = ws["zone"]
        wrows = "".join(f"<li>{dot(st)}<div><b>{e(t)}</b><p>{e(x)}</p></div></li>" for st, t, x in ws["rows"])
        weak_html = (f"<p class=wz><b>{e(z['label'])}</b>, buried since {date.fromisoformat(z['buried_on']):%d %b}, "
                     f"about {z['depth']:.0f} cm deep at Weissfluhjoch.</p><ul class=wstat>{wrows}</ul>")
    else:
        weak_html = "<p>No buried weak layer in the station profile right now.</p>"

    sig_html = "".join(f"<li>{dot(st)}<div><b>{e(t)}</b><p>{e(x)}</p></div></li>" for st, t, x in sig)

    return f"""
<section id=safer>
 <h2>What would make it safer</h2>
 <p class=lead>Which weather the snowpack needs to calm down, and whether the next 7 days deliver it. Computed from the
 forecast and the station profile on this page. <b>An interpretation aid, not an official SLF product</b>: the SLF bulletin
 decides the danger level.</p>
 {banner}

 <div class=probs2>
  <div class=prob2><h3>New snow and {gl('triebschnee', 'wind slabs')}: eases in days</h3>
   <p>Fresh snow and wind slabs bond to the snow below within a few days, as long as no new load comes on top.
   What helps: no new snow, light wind, and mild but not warm temperatures, which speed up
   {gl('setzung', 'settlement')}. After about {SETTLE_DAYS[0]}–{SETTLE_DAYS[1]} quiet days this problem usually eases.</p></div>
  <div class=prob2><h3>{gl('altschneeproblem', 'Persistent weak layers')}: takes weeks</h3>
   <p>Buried {gl('oberflaechenreif', 'surface hoar')}, {gl('kantig', 'facets')} and {gl('schwimmschnee', 'depth hoar')}
   stay weak for weeks. They gain strength only slowly, with a weak {gl('temperaturgradient', 'temperature gradient')}
   and no new loading. Even then a single skier can still trigger them at thin spots.</p></div>
 </div>

 <h3 class=sp-h>Daily calming checklist, next 7 days (new snow and wind slabs)</h3>
 <p class=small><span class='sf g'><b>{MARK[G]}</b></span> green = helps the snowpack calm down, <span class='sf a'><b>{MARK[A]}</b></span> amber = watch, <span class='sf r'><b>{MARK[R]}</b></span> red = works against it.
 New snow is the median at Weissfluhjoch (2660 m) with the wetter scenario in brackets. The critical amount comes from the
 loading table above. Ridge wind is the daily mean at about 3000 m. Temperature is the daily maximum at 2000 m:
 −3 to 0 °C is ideal; red means precipitation with a snow line above {SNOWLINE_RAIN} m. A quiet day has under {LOAD_CM} cm
 of new snow and no wind drifting fresh snow; the count includes the measured days before today.</p>
 <table class="calm stack"><thead><tr><th>Day</th><th>No loading (&lt;{LOAD_CM} cm)</th><th>3-day load below critical</th>
 <th>Light wind (&lt;{WIND_OK} km/h)</th><th>Gentle warming</th><th>Quiet days</th></tr></thead>
 <tbody>{''.join(trs)}</tbody></table>

 <div class=probs2>
  <div><h3 class=sp-h>Persistent weak layer status</h3>{weak_html}
   <p class=small>This improves over weeks. Real confirmation only comes from the field:
   no {gl('wumm', 'whumpfing')}, no {gl('fernausloesung', 'remote triggering')}, and an
   {gl('stabilitaetstest', 'ECT')} that shows no propagation.</p></div>
  <div><h3 class=sp-h>Signals it's getting safer</h3><ul class=wstat>{sig_html}</ul></div>
 </div>
</section>"""


CSS = """
.flagbox{border-radius:8px;padding:12px 16px;margin:4px 0 18px}
.flagbox h3{font-size:19px;margin:0 0 6px}.flagbox ul{margin:0;padding-left:20px}.flagbox li{margin:4px 0}
.flagbox.red{background:#c8102e;color:#fff}.flagbox.ok{background:light-dark(#e3f4e1,#173a26)}
.flagbox p{margin:0}
.probs2{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:20px 32px}
.prob2{background:var(--card);border-radius:8px;padding:12px 16px}.prob2 h3{font-size:18px;margin:0 0 6px}.prob2 p{margin:0}
.sf{display:inline-flex;gap:6px;align-items:baseline;font-size:14px}
.sf b{display:inline-grid;place-items:center;width:22px;height:22px;border-radius:50%;color:#fff;font-size:13px;flex:none}
.sf{align-items:center}
.sf.g b{background:#2e8b57}.sf.a b{background:#f0b400;color:#3a2a00}.sf.r b{background:#c8102e}
.calm td{vertical-align:middle}
.wstat{list-style:none;padding:0;margin:0}.wstat li{display:flex;gap:10px;padding:8px 0;border-top:1px solid var(--line)}
.wstat li{align-items:flex-start}.wstat li>.sf{flex:none;width:22px;margin-top:1px}.wstat li p{margin:2px 0 0;font-size:15px;color:var(--mute)}.wz{margin:0 0 6px}
"""
