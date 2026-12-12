"""'What would make it safer': calming checklist, weak-layer status, red flags,
and signals of improvement. Uses only data the page already computes.

An interpretation aid, not an official SLF product.
"""

import re
from datetime import date, timedelta
from html import escape as e

from . import config
from .i18n import _, fd
from .patterns import PATTERNS

G, A, R = "g", "a", "r"
MARK = {G: "<svg viewBox='0 0 24 24' width=14 height=14 fill=none stroke=currentColor stroke-width=3 stroke-linecap=round stroke-linejoin=round aria-hidden=true><path d='M20 6 9 17l-5-5'/></svg>", A: "<svg viewBox='0 0 24 24' width=14 height=14 fill=none stroke=currentColor stroke-width=3 stroke-linecap=round stroke-linejoin=round aria-hidden=true><path d='M12 6v7M12 18h.01'/></svg>", R: "<svg viewBox='0 0 24 24' width=14 height=14 fill=none stroke=currentColor stroke-width=3 stroke-linecap=round stroke-linejoin=round aria-hidden=true><path d='M18 6 6 18M6 6l12 12'/></svg>"}
WORD = {G: "good", A: "watch", R: "bad"}   # translated when used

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
                         _("{cm} cm (up to {hi})", cm=f"{hn:.0f}", hi=f"{hn90:.0f}"))
        # 2. 3-day load vs critical amount
        h3, crit = i["hn3"], i["crit"]
        if h3:
            st = G if h3["p90"] < crit else A if h3["p50"] < crit else R
            items["load3"] = (st, _("{cm} cm vs {crit} cm critical", cm=f"{h3['p50']:.0f}", crit=crit))
        else:
            items["load3"] = (A, _("no data"))
        # 3. ridge wind
        w = i["wind"]
        items["wind"] = ((G if w < WIND_OK else A if w < WIND_BAD else R, f"{w:.0f} km/h")
                         if w is not None else (A, _("no data")))
        # 4. gentle warming at 2000 m
        t, tp = t2000(fc, d), (t2000(fc, d - 1) if d else None)
        sl = fc["snowline"][d]["p50"] if fc["snowline"][d] else None
        if t is None:
            items["warm"] = (A, _("no data"))
        elif sl is not None and sl > SNOWLINE_RAIN and wet(fc, d):
            items["warm"] = (R, _("rain up to {m} m", m=f"{sl:.0f}"))
        elif t > 2 or (tp is not None and t - tp > 5):
            items["warm"] = (A, f"{t:+.0f} °C, " + (_("fast rise") if tp is not None and t - tp > 5 else _("warm")))
        elif -3 <= t <= 0:
            items["warm"] = (G, f"{t:+.0f} °C")
        else:
            items["warm"] = (A, f"{t:+.0f} °C, " + (_("cold: settles slowly") if t < -3 else _("mild")))
        # 5. quiet-day counter (notable loading = 5+ cm new snow, or wind drift of fresh snow)
        recent = sum((summit["daily"][k]["p50"] if summit["daily"][k] else 0) for k in range(max(0, d - 2), d + 1))
        drift = w is not None and w >= WIND_OK and recent >= LOAD_CM
        loading = hn >= LOAD_CM or drift
        quiet = 0 if loading else quiet + 1
        rows.append({"day": days[d], "items": items, "quiet": quiet, "loading": loading,
                     "why": _("new snow") if hn >= LOAD_CM else _("wind drift") if drift else ""})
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
    out.append((R if depth < 100 else A if depth < 150 else G, _("Depth of the main weak layer"),
                _("about {cm} cm.", cm=f"{depth:.0f}") + " "
                + (_("Within skier reach: a skier can still trigger it. It is out of reach once it lies "
                     "deeper than about 1 m under a well-bonded slab.")
                   if depth < 100 else _("Deeper than 1 m: harder to trigger, but avalanches that do "
                                         "release there are large. Thin spots (rocks, ridges) remain trigger points."))))
    if grad is None:
        out.append((A, _("Temperature gradient in the snowpack"), _("no recent measurement")))
    else:
        st = R if grad >= 10 else A if grad >= 5 else G
        out.append((st, _("Temperature gradient in the snowpack"),
                    _("about {g} °C/m over the last two nights (measured).", g=f"{grad:.0f}") + " "
                    + (_("Strong: the facets stay weak or get weaker.") if grad >= 10 else
                       _("Moderate: little change.") if grad >= 5 else
                       _("Weak: the grains can slowly round and bond, so the layer gains strength."))))
    if since is not None:
        st = R if since <= 2 else A if since <= 7 else G
        when = (_("today") if since == 0 else _("yesterday") if since == 1 else _("{n} days ago", n=since))
        out.append((st, _("Days since the last loading"),
                    _("Last loading {when} ({date}). Each new load stresses the weak layer again.",
                      when=when, date=fd(last_load, '%a %d %b'))))
    age = (_("1 day") if bdays == 1 else _("{n} days", n=bdays)) if bdays < 14 else _("{n} weeks", n=f"{weeks:.0f}")
    out.append((A if weeks < 3 else G, _("Time since burial"),
                age + ". " + _("Persistent weak layers typically need several weeks of quiet weather and a weak gradient to bond.")))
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
            flags.append((days[d], _("New 3-day load of about {cm} cm from {day}, above the critical amount of {crit} cm",
                                     cm=f"{load:.0f}", day=fd(days[d], '%a %d %b'), crit=ind[end]['crit'])))
            break
    # rain on the snowpack
    for d in range(n):
        sl = fc["snowline"][d]["p50"] if fc["snowline"][d] else None
        if sl is not None and sl > SNOWLINE_RAIN and wet(fc, d):
            flags.append((days[d], _("Snow line around {m} m on {day}: rain on the snowpack below that height",
                                     m=f"{sl:.0f}", day=fd(days[d], '%a %d %b'))))
            break
    # first dry (likely sunny) day after a storm
    for d in range(1, n):
        before = sum(p50[max(0, d - 3):d])
        if before >= 20 and p50[d] < 1 and not wet(fc, d):
            flags.append((days[d], _("{day} is the first dry, likely sunny day after {cm} cm of new snow: the sun warms "
                                     "the fresh slab and many people go out. Classic accident day.",
                                     day=fd(days[d], '%a %d %b'), cm=f"{before:.0f}")))
            break
    # return of Nordstau
    for d in range(1, min(n, len(pats))):
        p, q = pats[d], pats[d - 1]
        if p and p["dominant"] == "nordstau" and p["confidence"] >= 0.5 and (not q or q["dominant"] != "nordstau"):
            flags.append((days[d], _("Nordstau (NW–N flow) returns on {day} ({share} of members): new snow and wind "
                                     "loading on the weak layer", day=fd(days[d], '%a %d %b'), share=f"{p['confidence']:.0%}")))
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
        names = ", ".join(p["type"] for p in b["bulletin"]["problems"]) or _("none")
        out.append((G if only_pwl else R if has_new else A,
                    _("SLF drops the new-snow / wind-slab problem and lists only persistent weak layers"),
                    _("Not yet. Current problems: {names}.", names=names) if not only_pwl
                    else _("Yes. Current problems: {names}.", names=names)))
        txt = " ".join([p["comment"] for p in b["bulletin"]["problems"]] +
                       [b["bulletin"].get("tendency", ""), b["bulletin"].get("weather_review", "")]).lower()
        # English and German bulletin wording
        natural = re.search(r"natural (?:avalanche|release)|released naturally|spontaneous|spontane|selbstauslös", txt)
        out.append((A if natural else G, _("No natural avalanches mentioned"),
                    _("Not yet: the current bulletin still mentions natural avalanches.") if natural else
                    _("The current bulletin does not mention natural avalanches. (This page has no avalanche "
                      "observation reports; check the SLF bulletin map for observed avalanches.)")))
    else:
        out.append((A, _("SLF problem types"), _("Bulletin not available in this run.")))
    if sp and sp.get("days"):
        d = [r for r in sp["days"] if r.get("src") == "station"][-3:]
        if len(d) >= 2 and d[0].get("hs") is not None and d[-1].get("hs") is not None:
            ch = d[-1]["hs"] - d[0]["hs"]
            wmax = max((r.get("wind_max") or 0) for r in d)
            if ch < -1 and wmax < WIND_OK:
                st, txt = G, _("Yes: {ch} cm over {n} days with light wind (max {kmh} km/h). The snowpack is settling.",
                               ch=f"{ch:+.0f}", n=len(d), kmh=f"{wmax:.0f}")
            elif ch < -1:
                st, txt = A, _("Falling ({ch} cm) but with wind up to {kmh} km/h: partly wind erosion, which builds slabs elsewhere.",
                               ch=f"{ch:+.0f}", kmh=f"{wmax:.0f}")
            else:
                st, txt = R, _("Not yet: {ch} cm over {n} days (still loading).", ch=f"{ch:+.0f}", n=len(d))
            out.append((st, _("Station snow depth falling with light wind"), txt))
    return out


# ---------------------------------------------------------------- HTML

def dot(st, label=""):
    return f"<span class='sf {st}' title='{_(WORD[st])}'><b>{MARK[st]}</b>{e(label)}</span>"


def section(fc, pats, ind, regions, sp):
    rows = checklist(fc, pats, ind, sp)
    ws = weak_status(sp)
    flags = red_flags(fc, pats, ind)
    sig = signals(regions, sp)

    if flags:
        banner = (f"<div class='flagbox red'><h3>{_('Red flags in the 7-day forecast')}</h3><ul>"
                  + "".join(f"<li>{e(t)}</li>" for _d, t in flags) + "</ul></div>")
    else:
        banner = (f"<div class='flagbox ok'><h3>{_('No red flags in the 7-day forecast')}</h3><p>"
                  + _("No new critical load, no rain on the snowpack, no first sunny day after a storm and no return of "
                      "Nordstau expected.") + "</p></div>")

    trs = []
    for r in rows:
        it = r["items"]
        q = r["quiet"]
        qtxt = (_("loading day ({why})", why=r['why']) if r["loading"] else
                (_("1 quiet day") if q == 1 else _("{n} quiet days", n=q))
                + (" – " + _("new-snow problem settling") if q >= SETTLE_DAYS[0] else ""))
        qst = R if r["loading"] else G if q >= SETTLE_DAYS[0] else A
        trs.append(f"<tr><td data-l='{_('Day')}'><b>{fd(r['day'], '%a %d %b')}</b></td>"
                   f"<td data-l='{_('No loading')}'>{dot(*it['load'])}</td>"
                   f"<td data-l='{_('3-day load')}'>{dot(*it['load3'])}</td>"
                   f"<td data-l='{_('Ridge wind')}'>{dot(*it['wind'])}</td>"
                   f"<td data-l='{_('Warming')}'>{dot(*it['warm'])}</td>"
                   f"<td data-l='{_('Quiet days')}'>{dot(qst, qtxt)}</td></tr>")

    if ws:
        z = ws["zone"]
        wrows = "".join(f"<li>{dot(st)}<div><b>{e(t)}</b><p>{e(x)}</p></div></li>" for st, t, x in ws["rows"])
        weak_html = ("<p class=wz>" + _("<b>{label}</b>, buried since {date}, about {cm} cm deep at Weissfluhjoch.",
                                        label=e(z['label']), date=fd(date.fromisoformat(z['buried_on']), '%d %b'),
                                        cm=f"{z['depth']:.0f}") + f"</p><ul class=wstat>{wrows}</ul>")
    else:
        weak_html = f"<p>{_('No buried weak layer in the station profile right now.')}</p>"

    sig_html = "".join(f"<li>{dot(st)}<div><b>{e(t)}</b><p>{e(x)}</p></div></li>" for st, t, x in sig)

    return f"""
<section id=safer>
 <h2>{_("What would make it safer")}</h2>
 <p class=lead>{_("Which weather the snowpack needs to calm down, and whether the next 7 days deliver it. Computed from the "
   "forecast and the station profile on this page. <b>An interpretation aid, not an official SLF product</b>: the SLF bulletin "
   "decides the danger level.")}</p>
 {banner}

 <div class=probs2>
  <div class=prob2><h3>{_("New snow and {wind_slabs}: eases in days", wind_slabs=gl('triebschnee', _('wind slabs')))}</h3>
   <p>{_("Fresh snow and wind slabs bond to the snow below within a few days, as long as no new load comes on top. "
   "What helps: no new snow, light wind, and mild but not warm temperatures, which speed up {settlement}. "
   "After about {a}–{b} quiet days this problem usually eases.",
   settlement=gl('setzung', _('settlement')), a=SETTLE_DAYS[0], b=SETTLE_DAYS[1])}</p></div>
  <div class=prob2><h3>{_("{pwl}: takes weeks", pwl=gl('altschneeproblem', _('Persistent weak layers')))}</h3>
   <p>{_("Buried {hoar}, {facets} and {depth} stay weak for weeks. They gain strength only slowly, with a weak "
   "{gradient} and no new loading. Even then a single skier can still trigger them at thin spots.",
   hoar=gl('oberflaechenreif', _('surface hoar')), facets=gl('kantig', _('facets')),
   depth=gl('schwimmschnee', _('depth hoar')), gradient=gl('temperaturgradient', _('temperature gradient')))}</p></div>
 </div>

 <h3 class=sp-h>{_("Daily calming checklist, next 7 days (new snow and wind slabs)")}</h3>
 <p class=small>{_("{g} green = helps the snowpack calm down, {a} amber = watch, {r} red = works against it. "
 "New snow is the median at Weissfluhjoch (2660 m) with the wetter scenario in brackets. The critical amount comes from the "
 "loading table above. Ridge wind is the daily mean at about 3000 m. Temperature is the daily maximum at 2000 m: "
 "−3 to 0 °C is ideal; red means precipitation with a snow line above {rain} m. A quiet day has under {load} cm "
 "of new snow and no wind drifting fresh snow; the count includes the measured days before today.",
 g=f"<span class='sf g'><b>{MARK[G]}</b></span>", a=f"<span class='sf a'><b>{MARK[A]}</b></span>",
 r=f"<span class='sf r'><b>{MARK[R]}</b></span>", rain=SNOWLINE_RAIN, load=LOAD_CM)}</p>
 <table class="calm stack"><thead><tr><th>{_("Day")}</th><th>{_("No loading (&lt;{cm} cm)", cm=LOAD_CM)}</th><th>{_("3-day load below critical")}</th>
 <th>{_("Light wind (&lt;{kmh} km/h)", kmh=WIND_OK)}</th><th>{_("Gentle warming")}</th><th>{_("Quiet days")}</th></tr></thead>
 <tbody>{''.join(trs)}</tbody></table>

 <div class=probs2>
  <div><h3 class=sp-h>{_("Persistent weak layer status")}</h3>{weak_html}
   <p class=small>{_("This improves over weeks. Real confirmation only comes from the field: no {whumpf}, no {remote}, "
   "and an {ect} that shows no propagation.", whumpf=gl('wumm', _('whumpfing')),
   remote=gl('fernausloesung', _('remote triggering')), ect=gl('stabilitaetstest', 'ECT'))}</p></div>
  <div><h3 class=sp-h>{_("Signals it's getting safer")}</h3><ul class=wstat>{sig_html}</ul></div>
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
