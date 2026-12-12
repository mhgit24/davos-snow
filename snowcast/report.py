"""Render the self-contained HTML dashboard."""

import json
from datetime import datetime
from html import escape as e
from zoneinfo import ZoneInfo

from . import avalanche as av
from . import config
from .patterns import PATTERNS
from . import i18n, layout, safer, snowreport
from .i18n import _, fd

TZ = ZoneInfo(config.TIMEZONE)


def fmt_cm(x):
    return "–" if x is None else f"{x:.0f}"


def rng(s):
    return "–" if not s else f"{s['p10']:.0f}–{s['p90']:.0f}"


def render(fc, pats, regions, ind, raw, failed, run_utc, frames=None, sp=None):
    # point names in the page language (copies, the forecast itself is shared)
    fc = dict(fc, points={k: dict(p, meta=dict(p["meta"], name=_(p["meta"]["name"])))
                          for k, p in fc["points"].items()})
    days = fc["days"]
    pts = fc["points"]
    summit = pts[config.SUMMIT]
    # keep only days that have snow data for the summit
    nd = max((d + 1 for d in range(len(days)) if summit["daily"][d]), default=0)
    days = days[:nd]
    now = datetime.now(TZ)

    # ------------------------------------------------------------ headline
    w72 = summit["windows"]["72h"]
    best = max(range(min(7, nd)), key=lambda d: summit["daily"][d]["p50"] if summit["daily"][d] else -1)
    bs = summit["daily"][best]
    top_level = max((r["bulletin"]["max_level"] or 0 for r in regions.values()), default=0)
    span = f"{fd(days[0], '%a')}–{fd(days[min(2, nd - 1)], '%a')}"
    if w72 and w72["p50"] >= 5:
        headline = _("{cm} cm of new snow likely at {elev} m from today to {day}", cm=f"{w72['p50']:.0f}",
                     elev=summit['meta']['elev'], day=fd(days[min(2, nd - 1)], '%A'))
    elif bs and bs["p50"] >= 5:
        headline = _("Next real snowfall: {day} ({cm} cm likely up high)", day=fd(days[best], '%A'), cm=f"{bs['p50']:.0f}")
    else:
        headline = _("No significant snowfall in the coming week")
    pat_next = [p for p in pats[:7] if p]
    nord_days = [days[d] for d in range(min(7, nd)) if pats[d] and pats[d]["dominant"] == "nordstau"]
    sub = (_("Nordstau, the classic big-snow setup for Davos Klosters, dominates on {n} of the next 7 days.",
             n=len(nord_days)) if nord_days else
           _("Main pattern this week: {label}.", label=_(PATTERNS[pat_next[0]['dominant']]['label'])) if pat_next else "")

    def fig(label, s, note=""):
        if not s:
            return ""
        return (f"<div class=fig><b>{s['p50']:.0f}<small> cm</small></b>"
                f"<span>{e(label)}</span><em>likely range {s['p10']:.0f}–{s['p90']:.0f} cm{note}</em></div>")

    figs = "".join([
        fig(f"{span}, {summit['meta']['name']}", w72),
        fig(f"{span}, {pts[config.VILLAGE]['meta']['name']}", pts[config.VILLAGE]["windows"]["72h"]),
        fig(f"7 days, {summit['meta']['name']}", summit["windows"]["7d"]),
    ])
    lvl_fig = ""
    if top_level:
        lvl_fig = (f"<div class='fig lvl'><b style='--lv:{av.LEVEL_COLORS[top_level]}'>{top_level}</b>"
                   f"<span>SLF avalanche danger</span><em>{av.LEVEL_NAMES[top_level]}, "
                   f"Davos Klosters regions</em></div>")

    # ------------------------------------------------------------ chart data
    chart = {
        "days": [fd(d, "%a %d") for d in days],
        "points": [{"name": p["meta"]["name"], "elev": p["meta"]["elev"],
                    "d": [None if not s else [round(s["p10"], 1), round(s["p25"], 1), round(s["p50"], 1),
                                             round(s["p75"], 1), round(s["p90"], 1)]
                          for s in p["daily"][:nd]]}
                   for p in pts.values()],
        "pat": [None if not p else {"k": p["dominant"], "c": PATTERNS[p["dominant"]]["color"]}
                for p in pats[:nd]],
        "summit": list(pts).index(config.SUMMIT),
    }

    # ------------------------------------------------------------ sections
    chart_html = f"""<div class=chartbox>
   <div class=chartbar><span>{_("Daily new snow, cm. Bar: median; line: 10–90 % range; colour: weather pattern.")}</span>
    <select id=pt aria-label="{_("Forecast point")}">{''.join(f'<option value={i}{" selected" if i == chart["summit"] else ""}>{e(p["meta"]["name"])} {p["meta"]["elev"]} m</option>' for i, p in enumerate(pts.values()))}</select></div>
   <svg id=chart role=img aria-label="{_("Daily new snow forecast")}"></svg>
  </div>"""
    rules = "".join(f"<tr><td>{snowreport.gl(_(x))}</td><td>{snowreport.gl(_(y))}</td><td><span class='rk {k}'>{snowreport.gl(_(c))}</span></td></tr>"
                    for x, y, k, c in snowreport.RULES)
    rules_html = f"""<section id=rules><h2>{_("Start here")}</h2>
 <p>{_("This site combines weather forecasts, the SLF avalanche bulletin and snow station data for Davos Klosters. "
       "<b>Today</b> sums everything up; each card leads to a page with the details. Tap the <b>i</b> icon or "
       "<b>How to read this</b> for explanations, and any underlined word for its meaning.")}</p>
 <h3 class=sp-h>{_("How weak and strong layers form")}</h3>
 <div class=scroll><table class=rules><thead><tr><th>{_("Weather")}</th><th>{_("What forms")}</th><th>{_("Effect")}</th></tr></thead><tbody>{rules}</tbody></table></div></section>"""
    sec = {
        "chart": chart_html,
        "avalanche": bulletin_section(regions),
        "indicators": indicator_section(ind[:nd], days),
        "safer": safer.section(fc, pats, ind, regions, sp),
        "snowpack": snowreport.snowpack_section(sp),
        "maps": maps_section(frames),
        "elevation": elevation_section(pts, days),
        "patterns": pattern_section(pats[:nd], days),
        "snowline": snowline_section(fc["snowline"][:nd], pts, days),
        "models": model_section(summit, days, raw),
        "glossary": snowreport.glossary_section(),
        "method": method_section(failed, run_utc),
        "rules": rules_html,
    }
    ctx = {"fc": fc, "pats": pats, "regions": regions, "sp": sp, "days": days, "now": now, "span": span,
           "headline": headline, "sub": sub, "flags": safer.red_flags(fc, pats, ind),
           "check": safer.checklist(fc, pats, ind, sp)}
    body = layout.assemble(ctx, sec) + f"""
<script id=data type="application/json">{json.dumps(chart).replace("</", "<\\/")}</script>
<script id=frames type="application/json">{json.dumps(frames or []).replace("</", "<\\/")}</script>
"""
    patc = json.dumps({k: [_(v["label"]), v["color"]] for k, v in PATTERNS.items()})
    js_text = json.dumps({"now": _("(now)"), "in_h": _("(in {n} h)"), "in_d": _("(in {n} days)"),
                          "play": _("Play"), "pause": _("Pause"),
                          "map_alt": _("Forecast weather map of Europe, {label}")})
    page = (PAGE.replace("%BODY%", body).replace("%PATCOLORS%", patc).replace("%JSTEXT%", js_text)
            .replace("%LANG%", i18n.LANG).replace("%TITLE%", e(_("Davos Klosters snow outlook"))))
    page = page.replace("</style>", snowreport.CSS + safer.CSS + layout.CSS + "</style>", 1)
    js = snowreport.JS + "</script><script>" + layout.JS.replace("%GLINK%", e(_("All terms in the glossary →")))
    return page.replace("</body>", "<script>" + js + "</script>\n</body>")


# ---------------------------------------------------------------- bulletin

def rose(aspects, color):
    """Small compass with the affected aspects filled."""
    segs = []
    for i, a in enumerate(av.ASPECTS):
        a0, a1 = (i * 45 - 22.5 - 90), (i * 45 + 22.5 - 90)
        import math
        x0, y0 = 20 + 18 * math.cos(math.radians(a0)), 20 + 18 * math.sin(math.radians(a0))
        x1, y1 = 20 + 18 * math.cos(math.radians(a1)), 20 + 18 * math.sin(math.radians(a1))
        fill = color if a in aspects else "var(--rose)"
        segs.append(f"<path d='M20 20L{x0:.1f} {y0:.1f}A18 18 0 0 1 {x1:.1f} {y1:.1f}Z' fill='{fill}' stroke='var(--bg)' stroke-width=1.2 />")
    return f"<svg class=rose viewBox='0 0 40 40' aria-label='{e(_("Aspects: {list}", list=i18n.aspects(aspects)))}'>{''.join(segs)}<text x=20 y=7 text-anchor=middle>N</text></svg>"


def slf_url():
    return ("https://www.slf.ch/de/lawinenbulletin-und-schneesituation/" if i18n.LANG == "de"
            else "https://www.slf.ch/en/avalanche-bulletin-and-snow-situation/")


def bulletin_section(regions):
    if not regions:
        return (f"<section id=avalanche><h2>{_('Avalanche bulletin unavailable')}</h2><p>"
                + _("The SLF bulletin could not be fetched. Check it at <a href='{url}'>slf.ch</a> "
                    "or in the White Risk app before going off-piste.", url=slf_url()) + "</p></section>")
    groups = {}
    for rid, r in regions.items():
        b = r["bulletin"]
        key = (b["max_level"], b["start"], tuple((p["raw_type"], p["lower"], p["upper"], tuple(p["aspects"]), p["comment"])
                                                for p in b["problems"]))
        groups.setdefault(key, {"b": b, "names": []})["names"].append(r["name"])
    cards = []
    for g in groups.values():
        b = g["b"]
        lv = b["max_level"] or 0
        sub = next((r["sub"] for r in b["ratings"] if r["level"] == lv), "")
        probs = []
        for p in b["problems"]:
            elev = (_("above {m} m", m=p["lower"]) if p["lower"] and not p["upper"] else
                    _("below {m} m", m=p["upper"]) if p["upper"] and not p["lower"] else
                    f"{p['lower']}–{p['upper']} m" if p["lower"] else _("all elevations"))
            probs.append(f"<div class=prob>{rose(p['aspects'], av.LEVEL_COLORS.get(p['level'] or lv, '#888'))}"
                         f"<div><b>{e(p['type'])}</b><span>{e(elev)}; {e(i18n.aspects(p['aspects']) or '–')}</span></div></div>")
        comment = next((p["comment"] for p in b["problems"] if p["comment"]), "")
        valid = f"{fd(b['start'].astimezone(TZ), '%a %H:%M')} – {fd(b['end'].astimezone(TZ), '%a %H:%M')}"
        cards.append(f"""
<article class=bull>
 <div class=lvlbox style='--lv:{av.LEVEL_COLORS.get(lv, '#ccc')}'><b>{lv}{e(sub)}</b><span>{e(_(av.LEVEL_NAMES.get(lv, '?')))}</span></div>
 <div class=bmain>
  <h3>{e(', '.join(g['names']))}</h3>
  <p class=meta>{e(_("Valid {span}", span=valid))}{'. ' + e(_("Next update {when}", when=fd(datetime.fromisoformat(b['next_update'].replace('Z', '+00:00')).astimezone(TZ), '%a %H:%M'))) if b.get('next_update') else ''}</p>
  <div class=probs>{''.join(probs)}</div>
  {f"<p>{e(comment).replace(chr(10), '<br>')}</p>" if comment else ''}
  {f"<details><summary>{_('Snowpack and tendency')}</summary><p>{e(b['snowpack']).replace(chr(10), '<br>')}</p><p><b>{_('Tendency:')}</b> {e(b['tendency'])}</p></details>" if b['snowpack'] or b['tendency'] else ''}
  {f"<details><summary>{_('SLF weather review and forecast')}</summary><p>{e(b['weather_review']).replace(chr(10), '<br>')}</p><p>{e(b['weather_forecast']).replace(chr(10), '<br>')}</p></details>" if b['weather_review'] or b['weather_forecast'] else ''}
 </div>
</article>""")
    return f"""
<section id=avalanche>
 <h2>{_("Official avalanche bulletin (SLF)")}</h2>
 <p class=lead>{_("This is the bulletin from the WSL Institute for Snow and Avalanche Research SLF, "
   "the same one the White Risk app shows. It is the authority for any off-piste decision. "
   "Full bulletin and maps: <a href='{url}'>slf.ch</a> and <a href='https://www.whiterisk.ch'>whiterisk.ch</a>", url=slf_url())}</p>
 {''.join(cards)}
</section>"""


def indicator_section(ind, days):
    rows = []
    for d, i in enumerate(ind):
        flags = "".join(f"<li class={k}>{e(t)}</li>" for k, t in i["flags"]) or f"<li>{_('No notable weather loading')}</li>"
        hn3 = i["hn3"]
        rows.append(f"""
<tr><td data-l="{_('Day')}"><b>{fd(days[d], '%a %d %b')}</b> <span class='pill {i['level']}'>{_(i['level'])}</span></td>
<td data-l="{_('3-day new snow')}">{fmt_cm(hn3['p50'] if hn3 else None)} cm <small>({rng(hn3)})</small></td>
<td data-l="{_('Critical amount')}">{i['crit']} cm{'<br><small>' + e(', '.join(i['unfav'])) + '</small>' if i['unfav'] else ''}</td>
<td data-l="{_('Warning signs')}"><ul>{flags}</ul></td></tr>""")
    return f"""
<section id=indicators>
 <h2>{_("What the coming weather does to the snowpack")}</h2>
 <p class=lead>{_("Computed from the forecast at Weissfluhjoch, 2660 m. These are <b>weather warning signs</b>, not avalanche "
   "danger levels: they flag the classic triggers the SLF watches for (critical new-snow amount, wind drift, warming, rain on snow). "
   "The critical amount follows the Swiss rule of thumb: about 30–50 cm with favourable conditions, 20–30 cm mixed, "
   "10–20 cm when strong wind, cold or a weak old snowpack make it worse.")}</p>
 <table class="ind stack">
 <thead><tr><th>{_("Day and loading")}</th><th>{_("3-day new snow")}</th><th>{_("Critical amount")}</th><th>{_("Warning signs")}</th></tr></thead>
 <tbody>{''.join(rows)}</tbody></table>
</section>"""


# ---------------------------------------------------------------- maps

MAP_KEY = [
    ("swatch z5", "Background colour: height of the 500 hPa level (about 5500 m). Blue = low and cold air aloft "
     "(a trough), orange/red = high and warm (a ridge). The weather is steered along these colours."),
    ("swatch iso", "Black lines (isobars): air pressure at the surface in hPa. Close-together lines = strong wind. "
     "Wind blows roughly along the lines: anticlockwise around L, clockwise around H."),
    ("swatch pr", "Green to purple: precipitation in the 12 hours before the map time (ensemble average, mm)."),
    ("swatch dots", "Dots: the 51 model runs disagree most here. Expect this part of the map to change."),
    ("swatch star", "Pink star: Davos."),
]

GUIDE = [
    ("nordstau", "High to the west (Atlantic, Bay of Biscay), low to the north-east (Scandinavia, Baltic). "
     "Isobars run from north-west to south-east across Switzerland, tightly packed. Blue trough just east of the Alps."),
    ("west", "Isobars run west to east over France and Switzerland. Lows pass between Iceland and Scandinavia; "
     "fronts come in one after another."),
    ("south", "Blue trough over France or Spain, a low near the Gulf of Genoa. Isobars bend round from "
     "the south-west. Precipitation piles up on the south side of the Alps."),
    ("foehn", "Same shape as southern flow, but Davos lies in the dry lee: tight isobars across the Alps, "
     "no precipitation north of the main ridge."),
    ("high", "An H close to the Alps, few and widely spaced isobars, orange/red shading overhead."),
    ("east", "High over Scandinavia or Russia, low over the Mediterranean; isobars run east to west."),
]


def maps_section(frames):
    if not frames:
        return (f"<section id=maps><h2>{_('Weather maps')}</h2><p class=lead>"
                + _("The maps could not be created in this run; they will be back with the next update.") + "</p></section>")
    key = "".join(f"<li><i class='{c}'></i><span>{e(_(t))}</span></li>" for c, t in MAP_KEY)
    guide = "".join(f"<div class=pexp><i style='background:{PATTERNS[k]['color']}'></i><div><b>{e(_(PATTERNS[k]['label']))}</b>"
                    f"<p>{e(_(t))}</p></div></div>" for k, t in GUIDE)
    return f"""
<section id=maps>
 <h2>{_("Weather maps: the next 7 days")}</h2>
 <p class=lead>{_("The ECMWF ensemble average, every 12 hours. Step through the maps and watch the troughs, highs and lows "
   "move in. The text under each map explains what it means for Davos. Use the slider, the buttons or the ← → keys.")}</p>
 <div class=viewer id=viewer>
  <div class=vbar>
   <button id=prev aria-label="{_("Previous map")}">‹</button>
   <input id=slider type=range min=0 max={len(frames) - 1} value=0 aria-label="{_("Map time")}">
   <button id=next aria-label="{_("Next map")}">›</button>
   <button id=play aria-label="{_("Play")}">{_("Play")}</button>
  </div>
  <p class=vtime><b id=vlabel></b> <span id=vlead></span> <span id=vpat class=vpat></span></p>
  <div class=mapwrap><a id=maplink href="#maps" title="{_("Open full size")}"><img id=mapimg alt="{_("Forecast weather map of Europe")}" width=1056 height=1012></a></div>
  <p class=small>{_("Tap or click the map to open it full size.")}</p>
  <ul id=vtext class=vtext></ul>
 </div>
 <div class=mapinfo>
  <div><h3>{_("How to read the map")}</h3><ul class=key>{key}</ul></div>
  <div><h3>{_("Live radar: what is falling right now")}</h3>
   <p>{_("Radar shows current precipitation and the last few hours, not the coming days. For Switzerland the best source is "
   "MeteoSwiss: open <a href='{url}'>meteoswiss.admin.ch</a> (or the MeteoSwiss app) and choose the "
   "precipitation radar on the map. Use it on the day itself to see when a front reaches Davos.",
   url="https://www.meteoschweiz.admin.ch" if i18n.LANG == "de" else "https://www.meteoswiss.admin.ch")}</p></div>
 </div>
 <h3 class=gh>{_("What each weather pattern looks like on the map")}</h3>
 <div class=pexps>{guide}</div>
</section>"""


# ---------------------------------------------------------------- snow tables

def shade(cm):
    if cm is None:
        return ""
    a = min(cm / 40, 1)
    return f" style='--a:{a:.2f}'" + (" data-dk" if a >= 0.9 else "")


def elevation_section(pts, days):
    head = "".join(f"<th>{fd(d, '%a')}<br>{fd(d, '%d')}</th>" for d in days)
    rows = []
    for p in sorted(pts.values(), key=lambda p: -p["meta"]["elev"]):
        cells = []
        for s in p["daily"][:len(days)]:
            if not s:
                cells.append("<td>–</td>")
                continue
            cells.append(f"<td class=cell{shade(s['p50'])}><b>{s['p50']:.0f}</b>"
                         f"<small>{s['prob'][10] * 100:.0f}%</small></td>")
        rows.append(f"<tr><th class=rowh>{e(p['meta']['name'])}<small>{p['meta']['elev']} m</small></th>{''.join(cells)}</tr>")
    wins = []
    for p in sorted(pts.values(), key=lambda p: -p["meta"]["elev"]):
        w = p["windows"]
        wins.append(f"<tr><td>{e(p['meta']['name'])} <small>{p['meta']['elev']} m</small></td>"
                    + "".join(f"<td>{fmt_cm(w[k]['p50'] if w[k] else None)} <small>{rng(w[k])}</small></td>" for k in ("72h", "7d"))
                    + "".join(f"<td>{w['72h']['prob'][t] * 100:.0f}%</td>" if w["72h"] else "<td>–</td>" for t in (10, 30, 50))
                    + "</tr>")
    return f"""
<section id=elevation>
 <h2>{_("New snow by elevation and day")}</h2>
 <p class=lead>{_("Big number: median new snow in cm (unsettled, as measured on a snow board). "
   "Small number: chance of at least 10 cm that day. Darker means more snow.")}</p>
 <div class=scroll><table class=grid><thead><tr><th></th>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>
 <div class=scroll><table class=wins><thead><tr><th>{_("Point")}</th><th>{_("Today + 2 days")}</th><th>{_("Next 7 days")}</th><th>{_("≥10 cm in 3 days")}</th><th>≥30 cm</th><th>≥50 cm</th></tr></thead>
 <tbody>{''.join(wins)}</tbody></table></div>
</section>"""


def pattern_section(pats, days):
    rows, seen = [], []
    for d, p in enumerate(pats):
        if not p:
            continue
        segs = "".join(f"<i style='width:{v * 100:.1f}%;background:{PATTERNS[k]['color']}' title='{e(_(PATTERNS[k]['label']))} {v:.0%}'></i>"
                       for k, v in p["shares"].items())
        if p["dominant"] not in seen:
            seen.append(p["dominant"])
        rows.append(f"<div class=prow><span class=pd>{fd(days[d], '%a %d')}</span><span class=pbar>{segs}</span>"
                    f"<span class=pl><b>{e(_(PATTERNS[p['dominant']]['label']))}</b> {p['confidence']:.0%}, "
                    f"{e(i18n.aspect(av.compass(p['wind_dir'])))} {p['wind_avg_p50']:.0f} km/h</span></div>")
    expl = "".join(f"<div class=pexp><i style='background:{PATTERNS[k]['color']}'></i><div><b>{e(_(PATTERNS[k]['label']))}</b>"
                   f"<p>{e(_(PATTERNS[k]['meaning']))}</p></div></div>" for k in seen)
    return f"""
<section id=patterns>
 <h2>{_("Large-scale weather pattern")}</h2>
 <p class=lead>{_("Each ECMWF ensemble member (102 in total, IFS and AIFS) is classified by its 700 hPa flow (about 3000 m) "
   "and 500 hPa height over Davos. The bar shows how the members split; agreement above ~70 % is a confident signal. "
   "Wind is the ensemble-median daily mean at ridge level.")}</p>
 <div class=prows>{''.join(rows)}</div>
 <div class=pexps>{expl}</div>
</section>"""


def snowline_section(sl, pts, days):
    top = 2800
    marks, last = [], -999
    for p in sorted(pts.values(), key=lambda p: p["meta"]["elev"]):
        el = p["meta"]["elev"]
        if el - last < 300:
            continue
        last = el
        marks.append(f"<span class=mk style='left:{el / top * 100:.1f}%'>{e(p['meta']['name'].split()[0].split('/')[0])} {el}</span>")
    marks = "".join(marks)
    rows = []
    for d, s in enumerate(sl):
        if not s:
            continue
        l, m, h = (min(max(x, 0), top) / top * 100 for x in (s["p25"], s["p50"], s["p75"]))
        rows.append(f"<div class=srow><span class=pd>{fd(days[d], '%a %d')}</span><span class=strack>"
                    f"<i class=sband style='left:{l:.1f}%;width:{max(h - l, 0.8):.1f}%'></i>"
                    f"<i class=smed style='left:{m:.1f}%'></i></span><span class=sv>{s['p50']:.0f} m</span></div>")
    return f"""
<section id=snowline>
 <h2>{_("Snow line")}</h2>
 <p class=lead>{_("Estimated height where precipitation turns from rain to snow (where the median temperature is +1 °C), "
   "during the hours with precipitation. Shaded: middle 50 % of models and hours. Scale 0–{top} m.", top=top)}</p>
 <div class=srows><div class=srow><span class=pd></span><span class='strack axis'>{marks}</span><span class=sv></span></div>{''.join(rows)}</div>
</section>"""


def model_section(summit, days, raw):
    names = {m["id"]: m["name"] for m in config.MODELS}
    n = min(10, len(days))
    head = "".join(f"<th>{fd(d, '%a %d')}</th>" for d in days[:n])
    rows = []
    for m, meds in summit["model_medians"].items():
        if not any(x is not None for x in meds[:n]):
            continue
        members = None
        try:
            members = sum(1 for k in raw[m][0]["hourly"] if k.startswith("precipitation"))
        except Exception:
            pass
        rows.append(f"<tr><th class=rowh>{e(names.get(m, m))}<small>{_('{n} members', n=members or '?')}</small></th>"
                    + "".join(f"<td>{fmt_cm(x)}</td>" for x in meds[:n]) + "</tr>")
    blend = "".join(f"<td><b>{fmt_cm(s['p50'] if s else None)}</b></td>" for s in summit["daily"][:n])
    return f"""
<section id=models>
 <h2>{_("Model agreement at {name}", name=e(summit['meta']['name']))}</h2>
 <p class=lead>{_("Median daily new snow (cm) from each ensemble. The short-range MeteoSwiss models resolve the Alps best "
   "and get the most weight while they run; the global ensembles carry the outlook beyond day 5.")}</p>
 <div class=scroll><table class=models><thead><tr><th>{_("Model")}</th>{head}</tr></thead>
 <tbody>{''.join(rows)}<tr class=blend><th class=rowh>{_("Weighted blend")}</th>{blend}</tr></tbody></table></div>
</section>"""


def method_section(failed, run_utc):
    fail = ""
    if failed:
        fail = "<p class=warn>" + e(_("Missing this run: {list}", list="; ".join(n for n, _x in failed))) + "</p>"
    return f"""
<section id=method>
 <h2>{_("How this works")}</h2>
 {fail}
 <ol>
  <li>{_("<b>Ensembles.</b> Hourly precipitation and temperature for every member of six ensembles "
  "(MeteoSwiss ICON-CH1 and CH2, DWD ICON, ECMWF IFS and AIFS, NOAA GEFS) via Open-Meteo, with temperatures corrected to "
  "each point's real elevation.")}</li>
  <li>{_("<b>Rain or snow.</b> All snow at or below 0 °C, all rain at +2 °C or above, mixed in between.")}</li>
  <li>{_("<b>Depth.</b> Water turned into snow depth with a temperature-dependent density (Hedström &amp; Pomeroy): "
  "about 1 mm → 0.8 cm near 0 °C, 1 mm → 1.4 cm at −10 °C.")}</li>
  <li>{_("<b>Blend.</b> Each model gets a weight, shared across its members; the probabilities come from the pooled members. "
  "Multi-day totals only use models that cover the whole period, so they can differ from the sum of the daily medians. "
  "Today counts from midnight, including hours already past.")}</li>
  <li>{_("<b>Archive.</b> Every run and every SLF bulletin is stored, including the new snow SLF measured, so the forecasts "
  "can later be checked and corrected for this valley.")}</li>
 </ol>
 <p class=small>{_("Run {run}. Forecast data: Open-Meteo (CC BY 4.0), from MeteoSwiss, DWD, ECMWF and NOAA. "
 "Avalanche bulletin: WSL Institute for Snow and Avalanche Research SLF. This page is a personal forecasting tool, not an official "
 "product: for avalanche decisions, follow the SLF bulletin and local conditions.", run=e(run_utc))}</p>
</section>"""


PAGE = r"""<!DOCTYPE html>
<html lang=%LANG%><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>%TITLE%</title>
<meta name="claude:search" content="A snow and avalanche outlook dashboard for an alpine ski region. It shows daily new-snow forecasts by elevation from several weather-model ensembles, the large-scale weather pattern, snow line, model agreement, and the official avalanche bulletin with danger levels and problem aspects. Similar to a powder forecast or snow report.">
<link rel=preconnect href=https://fonts.googleapis.com><link rel=preconnect href=https://fonts.gstatic.com crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Red+Hat+Display:wght@500;700&family=Red+Hat+Text:wght@400;600&display=swap" rel=stylesheet>
<style>
:root{color-scheme:light dark;--bg:light-dark(#ffffff,#0b1424);--ink:light-dark(#0b1f4b,#e6ecf7);--mute:light-dark(#4c5a78,#9fb0cc);--line:light-dark(#dde3ee,#22314d);--band:#0b1f4b;--snow:light-dark(#1f6fb2,#6fb4ef);--acc:light-dark(#c40e52,#ff6b9d);--rose:light-dark(#e4e8f0,#24324c);--card:light-dark(#f4f6fa,#111d33)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 "Red Hat Text",system-ui,sans-serif;font-variant-numeric:tabular-nums;overflow-x:clip}
pre,.scroll{overflow-x:auto}html{scroll-padding-top:72px}
a{color:var(--snow)}
.wrap{max-width:1240px;margin:0 auto;padding:0 clamp(16px,3vw,32px)}
header{background:var(--band);color:#fff;padding:28px 0 24px}
header a{color:#cfe3ff}
.kick{margin:0 0 6px;color:#b8c6e6;font-size:14px}
h1,h2,h3{font-family:"Red Hat Display",system-ui,sans-serif;line-height:1.08;margin:0}
h1{font-size:clamp(30px,4.6vw,50px);max-width:20ch}
.sub{color:#dbe4f7;margin:10px 0 18px;max-width:62ch;font-size:17px}
.figs{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:2px;margin-bottom:18px;border-top:1px solid #2b417a;border-bottom:1px solid #2b417a}
.fig{padding:12px 14px 12px 0;display:flex;flex-direction:column}
.fig b{font:700 clamp(32px,4vw,44px)/1 "Red Hat Display",sans-serif}
.fig b small{font-size:18px;font-weight:500;color:#b8c6e6}
.fig span{font-weight:600;margin-top:4px}.fig em{font-style:normal;color:#b8c6e6;font-size:14px}
.fig.lvl b{display:inline-grid;place-items:center;width:52px;height:52px;background:var(--lv);color:#111;border-radius:4px;font-size:34px}
.chartbox{background:#fff;color:#0b1f4b;border-radius:6px;padding:12px 12px 4px}
.chartbar{display:flex;flex-wrap:wrap;gap:8px;justify-content:space-between;align-items:center;font-size:14px;color:#4c5a78}
select{font:inherit;font-size:16px;min-height:44px;padding:6px 10px;border:1px solid #c5cfe2;border-radius:6px;background:#fff;color:#0b1f4b}
select:focus-visible,a:focus-visible,summary:focus-visible{outline:3px solid var(--snow);outline-offset:2px}
#chart{width:100%;height:clamp(240px,34vw,340px);display:block}
#chart text{font:13px "Red Hat Text",sans-serif;fill:#4c5a78}
nav{position:sticky;top:0;z-index:5;background:var(--bg);border-bottom:1px solid var(--line)}
nav .wrap{display:flex;gap:22px;white-space:nowrap}nav a{flex:none;padding:12px 0;text-decoration:none;color:var(--ink);font-weight:600;font-size:15px}
@media(max-width:900px){nav{position:static}}
section{padding:40px 0 8px;border-bottom:1px solid var(--line)}
section:last-child{border:0}
h2{font-size:clamp(24px,3vw,32px);margin-bottom:8px}
.lead{color:var(--mute);max-width:75ch;margin:0 0 18px}
.bull{display:grid;grid-template-columns:110px minmax(0,1fr);gap:20px;padding:18px;background:var(--card);border-radius:8px;margin-bottom:14px}
@media(max-width:600px){.bull{grid-template-columns:1fr}}
.lvlbox{background:var(--lv);color:#111;border-radius:6px;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:14px 6px;align-self:start}
.lvlbox b{font:700 48px/1 "Red Hat Display",sans-serif}.lvlbox span{font-weight:600}
.bull h3{font-size:22px}.meta{color:var(--mute);font-size:14px;margin:4px 0 10px}
.probs{display:flex;flex-wrap:wrap;gap:12px 28px;margin-bottom:8px}
.prob{display:flex;gap:10px;align-items:center}.prob div{display:flex;flex-direction:column}.prob span{color:var(--mute);font-size:14px}
.rose{width:56px;height:56px;flex:none}.rose text{font-size:6px;fill:var(--ink);font-weight:700}
details{margin:6px 0}summary{cursor:pointer;font-weight:600;min-height:32px}
table{border-collapse:collapse;width:100%;font-size:15px}
th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
thead th{font-size:13px;color:var(--mute);font-weight:600}
.ind ul{margin:0;padding-left:18px}.ind li.critical{color:light-dark(#b0003a,#ff7aa6);font-weight:600}
small{color:var(--mute);font-size:13px}
.pill{display:inline-block;padding:2px 10px;border-radius:999px;font-weight:700;font-size:13px;text-transform:capitalize}
.pill.low{background:light-dark(#e3f4e1,#173a26);color:light-dark(#1d5b2a,#9be0a9)}.pill.elevated{background:#ffd76a;color:#4a3500}.pill.high{background:var(--acc);color:#fff}
.grid{width:auto;min-width:100%}.grid th,.grid td{text-align:center;padding:6px 4px;min-width:48px}
.grid .rowh,.models .rowh{text-align:left;white-space:nowrap;position:sticky;left:0;background:var(--bg);z-index:1}
.rowh small{display:block}
.cell{background:color-mix(in srgb,var(--snow) calc(var(--a)*55%),transparent)}.cell[data-dk]{background:var(--snow)}
.cell b{display:block;font-size:17px}.cell small{font-size:13px}
.cell small{color:var(--ink)}.cell[data-dk],.cell[data-dk] small{color:var(--bg)}
.wins{margin-top:18px}.wins td{white-space:nowrap}
.prows{display:grid;gap:6px}
.prow,.srow{display:grid;grid-template-columns:62px minmax(0,1fr) minmax(0,1.1fr);gap:12px;align-items:center}
@media(max-width:600px){.prow{grid-template-columns:54px minmax(0,1fr)}.prow .pl{grid-column:1/-1;margin-top:-4px;margin-bottom:6px}}
.pd{font-weight:600;font-size:14px}
.pbar{display:flex;height:22px;border-radius:4px;overflow:hidden;background:var(--rose)}.pbar i{display:block;height:100%}
.pl{font-size:14px;color:var(--mute)}.pl b{color:var(--ink)}
.pexps{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:16px;margin:24px 0}
.pexp{display:flex;gap:10px}.pexp i{flex:none;width:14px;height:14px;border-radius:3px;margin-top:5px}.pexp p{margin:2px 0 0;color:var(--mute);font-size:15px}
.srows{display:grid;gap:6px}.srow{grid-template-columns:62px minmax(0,1fr) 70px}
.strack{position:relative;height:18px;background:var(--rose);border-radius:4px}
.strack.axis{background:none;height:22px}
.mk{position:absolute;top:0;transform:translateX(-50%);font-size:12px;color:var(--mute);white-space:nowrap}
.mk::after{content:"";position:absolute;left:50%;top:16px;height:8px;border-left:1px solid var(--mute)}
.sband{position:absolute;top:0;bottom:0;background:color-mix(in srgb,var(--snow) 45%,transparent);border-radius:4px}
.smed{position:absolute;top:-3px;bottom:-3px;width:3px;margin-left:-1px;background:var(--ink)}
.sv{font-size:14px;font-weight:600;text-align:right}
.models td{text-align:center}.models .blend td,.models .blend th{border-top:2px solid var(--ink)}
button{font:inherit;font-weight:600;min-height:44px;min-width:44px;padding:0 14px;border:1px solid var(--line);border-radius:6px;background:var(--card);color:var(--ink);cursor:pointer}
button:focus-visible,input:focus-visible{outline:3px solid var(--snow);outline-offset:2px}
.viewer{background:var(--card);border-radius:8px;padding:12px}
.vbar{display:flex;gap:8px;align-items:center}.vbar input{flex:1;accent-color:var(--snow);min-height:44px}
#prev,#next{font-size:24px;padding:0}
.vtime{margin:6px 0 8px;font-size:17px}.vtime span{color:var(--mute);font-size:15px}
.vpat{display:inline-block;color:#fff!important;padding:1px 10px;border-radius:999px;font-weight:600;margin-left:6px}
.mapwrap{background:#fff;border-radius:6px;overflow:hidden;max-width:880px}
.mapwrap img{display:block;width:100%;height:auto}
.vtext{margin:10px 0 2px;padding-left:20px;max-width:80ch}.vtext li{margin-bottom:4px}.vtext li:last-child{color:var(--mute)}
.vtext li.res{font-weight:600}
.mapinfo{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:28px;margin-top:24px}
.mapinfo h3,.gh{font-size:20px;margin-bottom:8px}.gh{margin-top:26px}
.key{list-style:none;padding:0;margin:0;display:grid;gap:10px}.key li{display:flex;gap:10px;font-size:15px}
.swatch{flex:none;width:22px;height:16px;border-radius:3px;margin-top:4px}
.z5{background:linear-gradient(90deg,#4575b4,#ffffbf,#d73027);opacity:.7}
.iso{background:linear-gradient(transparent 7px,#000 7px,#000 9px,transparent 9px)}
.pr{background:linear-gradient(90deg,#a8e6a1,#1d9a8a,#2563c9,#6b2fbf)}
.dots{background:radial-gradient(#4a4a4a 1.2px,transparent 1.6px) 0 0/5px 5px}
.star{background:none;color:#e0115f;font-style:normal}.star::before{content:"★";font-size:18px;line-height:16px}
#method ol{max-width:75ch;padding-left:20px}#method li{margin-bottom:8px}
.small{font-size:14px;color:var(--mute);max-width:80ch}
.warn{color:var(--acc);font-weight:600}
@media(max-width:600px){table{font-size:14px}.stack thead{display:none}.stack tr{display:grid;padding-block:10px;border-bottom:1px solid var(--line)}.stack td{display:flow-root;border:0;padding:3px 0;padding-inline-start:8em}.stack td::before{content:attr(data-l);float:inline-start;width:7.5em;margin-inline-start:-8em;color:var(--mute);font-size:13px}.stack td[data-l=Day]{padding-inline-start:0}.stack td[data-l=Day]::before{content:none}}
@media(prefers-reduced-motion:reduce){*{transition:none!important}}
</style></head><body>
%BODY%
<script>
{
const D=JSON.parse(document.getElementById('data').textContent),TX=%JSTEXT%;
const svg=document.getElementById('chart'),sel=document.getElementById('pt');
const NS='http://www.w3.org/2000/svg';
function el(n,a,t){const x=document.createElementNS(NS,n);for(const k in a)x.setAttribute(k,a[k]);if(t!=null)x.textContent=t;svg.appendChild(x);return x}
function draw(){
  const W=svg.clientWidth,H=svg.clientHeight;if(!W)return;
  svg.setAttribute('viewBox',`0 0 ${W} ${H}`);svg.textContent='';
  const p=D.points[+sel.value],n=D.days.length;
  const L=34,R=6,T=10,B=40,cw=(W-L-R)/n;
  const vmax=Math.max(10,...p.d.filter(Boolean).map(v=>v[4]));
  const step=vmax>60?20:vmax>25?10:5,top=Math.ceil(vmax/step)*step;
  const y=v=>T+(H-T-B)*(1-v/top);
  for(let v=0;v<=top;v+=step){el('line',{x1:L,x2:W-R,y1:y(v),y2:y(v),stroke:'#dde3ee'});el('text',{x:L-6,y:y(v)+4,'text-anchor':'end'},v)}
  const every=cw<34?2:1;
  p.d.forEach((v,i)=>{
    const cx=L+cw*i+cw/2,bw=Math.max(4,Math.min(30,cw*.6));
    const pc=D.pat[i];
    if(v){
      el('line',{x1:cx,x2:cx,y1:y(v[4]),y2:y(v[0]),stroke:'#0b1f4b','stroke-width':1.5});
      el('rect',{x:cx-bw/2,y:y(v[2]),width:bw,height:Math.max(0,y(0)-y(v[2])),fill:pc?pc.c:'#1f6fb2',rx:2});
      if(v[2]>=1&&cw>=26)el('text',{x:cx,y:y(Math.max(v[2],v[4]))-5,'text-anchor':'middle','font-weight':700,fill:'#0b1f4b'},Math.round(v[2]));
    }
    if(i%every===0){const d=D.days[i].split(' ');el('text',{x:cx,y:H-B+18,'text-anchor':'middle'},d[0]);el('text',{x:cx,y:H-B+33,'text-anchor':'middle'},d[1])}
  });
}
sel.addEventListener('change',draw);
const F=JSON.parse(document.getElementById('frames').textContent);
if(F.length){
  const img=document.getElementById('mapimg'),sl=document.getElementById('slider'),pl=document.getElementById('play');
  const PC=%PATCOLORS%;
  let cur=0,timer=null;
  F.forEach(f=>{const i=new Image();i.src=f.src});
  function show(i){
    cur=Math.max(0,Math.min(F.length-1,i));const f=F[cur];sl.value=cur;img.src=f.src;document.getElementById('maplink').href=f.src;
    img.alt=TX.map_alt.replace('{label}',f.label);
    document.getElementById('vlabel').textContent=f.label;
    document.getElementById('vlead').textContent=f.lead<=0?TX.now:(f.lead<48?TX.in_h.replace('{n}',f.lead):TX.in_d.replace('{n}',Math.round(f.lead/24)));
    const vp=document.getElementById('vpat');
    if(f.pattern&&PC[f.pattern]){vp.textContent=PC[f.pattern][0];vp.style.background=PC[f.pattern][1];vp.hidden=false}else vp.hidden=true;
    const ul=document.getElementById('vtext');ul.textContent='';
    f.text.forEach(t=>{const li=document.createElement('li');li.textContent=t;if(t.startsWith('→'))li.className='res';ul.appendChild(li)});
  }
  function stop(){clearInterval(timer);timer=null;pl.textContent=TX.play}
  document.getElementById('prev').addEventListener('click',()=>{stop();show(cur-1)});
  document.getElementById('next').addEventListener('click',()=>{stop();show(cur+1)});
  sl.addEventListener('input',()=>{stop();show(+sl.value)});
  pl.addEventListener('click',()=>{if(timer){stop();return}if(cur>=F.length-1)show(0);pl.textContent=TX.pause;timer=setInterval(()=>{if(cur>=F.length-1)stop();else show(cur+1)},1400)});
  document.addEventListener('keydown',ev=>{if(ev.target.closest&&ev.target.closest('select,input:not([type=range])'))return;
    if(ev.key==='ArrowRight'){ev.preventDefault();stop();show(cur+1)}else if(ev.key==='ArrowLeft'){ev.preventDefault();stop();show(cur-1)}});
  show(0);
}
const ro=new ResizeObserver(draw);ro.observe(svg);draw();
}
</script>
</body></html>"""
