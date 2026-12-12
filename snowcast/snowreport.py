"""HTML for the season snowpack section and the glossary."""

import json
import re
from datetime import date
from html import escape as e

from . import avalanche as av
from .colors import ink_on
from . import i18n
from .i18n import _, fd
from .snowpack import TYPES, WEAK, GRAD_FACET, GRAD_STRONG

# ---------------------------------------------------------------- glossary
# key: (German, English, explanation)
GLOSSARY = [
    ("schneedecke", "Schneedecke", "Snowpack",
     "All the snow lying on the ground, built up layer by layer by every snowfall of the winter."),
    ("aufbau", "Schneedeckenaufbau", "Snowpack structure",
     "How the layers are stacked and how well they bond. A good structure is strong layers that get gradually softer "
     "towards the top. A poor one has a weak layer under a stiffer slab."),
    ("schicht", "Schicht / Schichtgrenze", "Layer / layer interface",
     "Each snowfall, wind event or surface change creates a layer. Avalanches usually release where two layers "
     "meet and do not bond well."),
    ("hs", "Gesamtschneehöhe (HS)", "Snow depth (HS)",
     "Total depth of the snowpack, in cm. Measured automatically by the IMIS stations with an ultrasonic sensor."),
    ("neuschnee", "Neuschnee (HN)", "New snow (HN)",
     "Snow that fell in the last 24 hours (or the last few days). Fresh snow is light and loosely bonded; it settles "
     "and strengthens over the following days."),
    ("altschnee", "Altschnee", "Old snow",
     "Snow from earlier snowfalls, below the new snow. Its condition decides whether new snow sits on a good or a "
     "bad foundation."),
    ("setzung", "Setzung", "Settlement",
     "The snowpack slowly compacts under its own weight. Settlement is fastest in new snow and in mild weather, and "
     "it makes the snowpack stronger."),
    ("metamorphose", "Schneeumwandlung (Metamorphose)", "Snow metamorphism",
     "Snow crystals change shape all the time once they are on the ground. The direction they change in depends "
     "mainly on the temperature gradient."),
    ("abbauend", "Abbauende Umwandlung", "Rounding (equilibrium metamorphism)",
     "With a weak temperature gradient (below about 5 °C/m) crystals become small and round and bond well to each "
     "other. The snowpack gets stronger. This is the 'good' process."),
    ("aufbauend", "Aufbauende Umwandlung", "Faceting (kinetic growth)",
     "With a strong temperature gradient (above about 10 °C/m) water vapour moves from the warm bottom to the cold "
     "top and grows angular, poorly bonded crystals. The snowpack gets weaker. This is the 'bad' process."),
    ("temperaturgradient", "Temperaturgradient", "Temperature gradient",
     "How quickly the temperature changes through the snowpack, in °C per metre. The ground under the snow stays "
     "near 0 °C; on a clear night the surface can drop to −20 °C. In a 50 cm snowpack that is (0 − (−20)) / 0.5 = "
     "40 °C/m: very strong. Thin snowpacks plus cold, clear nights give the strongest gradients."),
    ("kantig", "Kantige Kristalle (Facetten)", "Facets / faceted crystals",
     "Angular, sugary grains with flat faces, formed by faceting. They bond poorly and can stay weak for weeks or "
     "months: the main reason for a persistent weak layer."),
    ("schwimmschnee", "Schwimmschnee / Becherkristalle", "Depth hoar",
     "Large (2–5 mm), cup-shaped, striated crystals at the bottom of a thin snowpack after a long period of strong "
     "gradient. Very weak, like loose sugar ('swimming' snow). Typical for early-season snow that lay thin for weeks."),
    ("oberflaechenreif", "Oberflächenreif", "Surface hoar",
     "Feathery ice crystals that grow on the snow surface on clear, calm, humid nights, like frost on a car. "
     "Harmless on the surface, but once buried by new snow it is one of the most dangerous weak layers: thin, "
     "fragile and hard to spot."),
    ("kruste", "Schmelzharschkruste", "Melt-freeze crust",
     "A hard layer formed when the surface melts (sun, warm air, rain) and refreezes. Strong itself, but new snow "
     "bonds badly to it, and facets often form right above or below it."),
    ("triebschnee", "Triebschnee", "Wind-drifted snow / wind slab",
     "Snow moved by wind from the windward side to the lee side of ridges and slopes, where it is deposited as a "
     "dense, cohesive layer. Wind from 20–30 km/h moves loose snow. Wind slabs are the most common avalanche problem."),
    ("brett", "Schneebrett / Brett", "Slab / slab avalanche",
     "A cohesive layer of snow lying on a weak layer. When the weak layer fails, the whole slab breaks away at once: "
     "the slab avalanche, responsible for almost all avalanche deaths."),
    ("schwachschicht", "Schwachschicht", "Weak layer",
     "A layer that breaks easily: facets, depth hoar, buried surface hoar, or loose snow on a crust. A weak layer "
     "plus a slab on top is the recipe for a slab avalanche."),
    ("altschneeproblem", "Altschneeproblem", "Persistent weak layer problem",
     "SLF's avalanche problem for weak layers deep in the old snow. Hard to recognise from the surface, can be "
     "triggered from far away, and lasts a long time. The hardest problem to manage; the main response is "
     "conservative terrain choice."),
    ("lawinenproblem", "Lawinenproblem", "Avalanche problem",
     "SLF describes the danger with five typical problems: new snow, wind-drifted snow, persistent weak layers "
     "(old snow), wet snow and gliding snow. Each needs different behaviour in the terrain."),
    ("gefahrenstufe", "Gefahrenstufe", "Danger level",
     "The five-level European scale: 1 low, 2 moderate, 3 considerable, 4 high, 5 very high. Most fatal accidents "
     "happen at level 2 and 3. SLF adds −, = or + to show whether the danger is at the lower, middle or upper end."),
    ("zusatzbelastung", "Zusatzbelastung", "Additional load",
     "Weight added to the snowpack: a single skier is a small load, a group without spacing or a snowmobile a "
     "large one. At level 3 a small load can already be enough to trigger an avalanche."),
    ("fernausloesung", "Fernauslösung", "Remote triggering",
     "An avalanche released from a distance, e.g. from flat terrain below or beside a slope. A clear sign of a "
     "very weak layer that is under tension."),
    ("wumm", "Wummgeräusch / Risse", "Whumpf / shooting cracks",
     "A 'whumpf' sound when the snowpack collapses under you, or cracks shooting away from your skis. Alarm signs: "
     "the weak layer is breaking right now."),
    ("kritischeneuschneemenge", "Kritische Neuschneemenge", "Critical new-snow amount",
     "The amount of new snow in 1–3 days above which the danger reaches at least level 3: about 10–20 cm with "
     "unfavourable conditions (strong wind, cold, poor old snow), 20–30 cm average, 30–50 cm favourable."),
    ("exposition", "Exposition", "Aspect",
     "The compass direction a slope faces. Shady slopes (north-west via north to east) stay cold, so faceting is "
     "stronger and weak layers last longer there. The station on this page stands on flat ground, so shady slopes "
     "are usually worse than shown."),
    ("strahlungsnacht", "Strahlungsnacht", "Clear (radiative) night",
     "A clear night when the snow surface loses heat to space and becomes much colder than the air, often by "
     "10–20 °C. Drives both faceting and surface hoar."),
    ("taupunkt", "Taupunkt", "Dew point",
     "The temperature at which the air is saturated with water vapour. When the snow surface cools below the dew "
     "point, vapour deposits on it as surface hoar."),
    ("nietentest", "Nietentest", "Threshold sum approach ('lemons')",
     "A Swiss/Canadian checklist for snow profiles: the more 'lemons' (weak grains, large grains, big hardness "
     "difference, weak layer less than 1 m deep, thin weak layer...) a layer has, the more likely it is to fail. "
     "The checks on this page are a simplified version without a real profile."),
    ("stabilitaetstest", "Rutschblock / ECT", "Stability tests",
     "Tests done in a snow pit: the Rutschblock (a skier loads an isolated block) and the Extended Column Test "
     "(tapping on a column). They show if, how easily, and how widely a weak layer breaks."),
    ("imis", "IMIS-Station", "IMIS station",
     "Automatic stations of the Intercantonal Measurement and Information System, run with SLF, about 180 across "
     "the Swiss Alps. They measure snow depth, temperatures, wind and more every 30 minutes."),
]
GL_KEYS = {k for k, *_ in GLOSSARY}


def links(html):
    """Turn [[label|key]] in already-escaped HTML into glossary links."""
    return re.sub(r"\[\[([^|\]]+)\|([a-z]+)\]\]",
                  lambda m: f"<a class=gl href='#g-{m.group(2)}'>{m.group(1)}</a>" if m.group(2) in GL_KEYS else m.group(1),
                  html)


def gl(text):
    """Escape text, then turn [[label|key]] into glossary links."""
    t = e(text)
    return re.sub(r"\[\[([^|\]]+)\|([a-z]+)\]\]",
                  lambda m: f"<a class=gl href='#g-{m.group(2)}'>{m.group(1)}</a>" if m.group(2) in GL_KEYS else m.group(1),
                  t)


def glossary_section():
    items = "".join(f"<div class=gterm id='g-{k}'><dt><b>{e(de)}</b> <span>{e(en)}</span></dt><dd>{e(_(x))}</dd></div>"
                    for k, de, en, x in GLOSSARY)
    return f"""
<section id=glossary>
 <h2>{_("Glossary")}</h2>
 <p class=lead>{_("The basic terms of snow and avalanche science, German first (as used by SLF and in Swiss courses), then English. "
   "Underlined words elsewhere on the page link here.")}</p>
 <dl class=gloss>{items}</dl>
</section>"""


# ---------------------------------------------------------------- snowpack section

RULES = [
    ("Thin snowpack + cold, clear nights", "Strong [[temperature gradient|temperaturgradient]] → [[facets|kantig]] and "
     "[[depth hoar|schwimmschnee]]", "weak", "Weak for weeks to months"),
    ("Clear, calm, humid nights", "[[Surface hoar|oberflaechenreif]] on top", "weak", "Very weak once buried"),
    ("Wind 20–30 km/h or more with loose snow", "[[Wind slabs|triebschnee]] on lee slopes", "weak", "The slab that can be triggered"),
    ("Warm day or rain, then frost", "[[Melt-freeze crust|kruste]]", "mixed", "Poor bonding for the next snow"),
    ("Mild, cloudy, thick snowpack", "[[Settlement|setzung]] and [[rounding|abbauend]]", "good", "Stronger, safer"),
    ("Big snowfall on a weak layer", "Load on the [[weak layer|schwachschicht]]", "weak", "Danger rises sharply"),
]


def snowpack_section(sp):
    if not sp or not sp.get("days"):
        return (f"<section id=snowpack><h2>{_('Snowpack this season')}</h2><p class=lead>"
                + _("No snowpack yet this season, or the data could not be loaded in this run.") + "</p></section>")
    days, stacks = sp["days"], sp["stacks"]
    today = days[-1]
    stack = stacks[-1]
    first_station = sp.get("first_station_day")
    st = sp["station"]

    # --- today's profile (top first)
    total = sum(L["t"] for L in stack) or 1
    weak_dates = set()
    for z in sp["weak"]:
        weak_dates.add(z["from"])
    # merge runs of thin layers (< 4 cm) so every row stays readable
    groups = []
    for L in stack:
        if L["t"] < 4 and groups and groups[-1]["thin"]:
            g = groups[-1]
            g["t"] += L["t"]
            g["kinds"].append(L["k"])
        else:
            groups.append({"t": L["t"], "kinds": [L["k"]], "date": L["date"], "thin": L["t"] < 4})
    rows = []
    for g in reversed(groups):
        ks = g["kinds"]
        k = next((x for x in ("hoar", "depth", "facets", "crust", "slab", "settled", "new") if x in ks), ks[0])
        name, color = TYPES[k]
        name = _(name)
        extra = ""
        if len(ks) > 1:
            name = _("Thin old layers")
            # German nouns keep their capital letter
            low = (lambda s: s) if i18n.LANG == "de" else str.lower
            extra = ", ".join(dict.fromkeys(low(_(TYPES[x][0]).split(" (")[0]) for x in ks)) + ", "
        h = max(40 if len(ks) > 1 else 30, g["t"] / total * 420)
        size = _("{cm} cm, from {date}", cm=f"{g['t']:.0f}", date=fd(date.fromisoformat(g['date']), '%d %b'))
        rows.append(f"<div class='pl{' weak' if k in WEAK else ''}' style='min-height:{h:.0f}px;flex:none;background:{color};"
                    f"color:{ink_on(color)}'>"
                    f"<span>{e(name)}</span><small>{e(extra)}{e(size)}</small></div>")
    profile = "".join(rows)

    zones = []
    for z in sp["weak"]:
        checks = "".join(f"<li class={'y' if ok else 'n'}><b>{"<svg viewBox='0 0 24 24' width=14 height=14 fill=none stroke=currentColor stroke-width=3 stroke-linecap=round stroke-linejoin=round aria-label=yes><path d='M20 6 9 17l-5-5'/></svg>" if ok else '–'}</b> {e(lbl)} <small>{e(note)}</small></li>"
                         for lbl, ok, note in z["checks"])
        verdict = (_("Many warning signs: this layer is a likely failure plane for slab avalanches.")
                   if z["score"] >= 4 else
                   _("Several warning signs: treat this layer as a potential failure plane.") if z["score"] == 3 else
                   _("Few warning signs at the moment."))
        span = (fd(date.fromisoformat(z['from']), '%d %b') if z["from"] == z["to"] else
                f"{fd(date.fromisoformat(z['from']), '%d %b')} – {fd(date.fromisoformat(z['to']), '%d %b')}")
        zones.append(f"""
<div class=zone><h4>{e(z['label'])} <small>{e(_("layers from {span}, buried since {date}", span=span, date=fd(date.fromisoformat(z['buried_on']), '%d %b')))}</small></h4>
<p class=zscore>{_("<b>{n} of 5</b> warning signs ([[threshold check|nietentest]])", n=z['score'])}</p>
<ul class=checks>{checks}</ul><p>{e(verdict)}</p></div>""")
    zones_html = links("".join(zones))
    if not zones:
        zones_html = f"<p>{_('No buried weak layer in the model right now.')}</p>"

    slf_now = sp["slf"][-1] if sp["slf"] else None

    # --- story
    kinds = {"load": (_("Loading"), "#c40e52"), "snow": (_("Snowfall"), "#1f6fb2"),
             "weak": (_("Weakening"), "#b8440f"), "good": (_("Strengthening"), "#2e8b57")}
    chapters = "".join(
        f"<li><span class=chd>{fd(date.fromisoformat(c['start']), '%d %b')}"
        f"{'' if c['start'] == c['end'] else ' – ' + fd(date.fromisoformat(c['end']), '%d %b')}</span>"
        f"<span class=chk style='background:{kinds[c['kind']][1]}'>{kinds[c['kind']][0]}</span>"
        f"<span class=cht>{gl(c['text'])}</span></li>" for c in sp["story"])

    slf_hist = "".join(
        f"<li><b>{fd(date.fromisoformat(x['date']), '%a %d %b')}</b> <span class=lvchip style='background:{av.LEVEL_COLORS.get(x['level'], '#ccc')}'>"
        f"{x['level'] or '?'}{e(x['sub'] or '')}</span> <small>{e(', '.join(x['problems']))}</small><p>{e(x['text'])}</p></li>"
        for x in reversed(sp["slf"]))

    rules = "".join(f"<tr><td>{gl(_(a))}</td><td>{gl(_(b))}</td><td><span class='rk {k}'>{gl(_(c))}</span></td></tr>"
                    for a, b, k, c in RULES)

    legend = "".join(f"<span><i style='background:{c}'></i>{e(_(n))}</span>" for k, (n, c) in TYPES.items())

    chart = {
        "d": [{"date": r["date"], "hs": r.get("hs"), "hn": r.get("hn"), "tmin": r.get("ta_min"), "tmax": r.get("ta_max"),
               "tss": r.get("tss_night"), "est": r.get("tss_est"), "g": r.get("grad"), "w": r.get("wind_max"),
               "lv": r.get("level"), "src": r.get("src"),
               "ev": [x[1] for x in sp["events"][i]]} for i, r in enumerate(days)],
        "s": [[[L["k"], L["t"]] for L in s] for s in stacks],
        "types": {k: [_(v[0]), v[1]] for k, v in TYPES.items()},
        "lvc": av.LEVEL_COLORS,
        "station_from": first_station,
        "gf": GRAD_FACET, "gs": GRAD_STRONG,
        "tx": {"locale": _("en-GB"), "layers": _("Snowpack layers (cm)"), "measured": _("measured →"),
               "temp": _("Temperature (°C): air band, snow surface at night (line)"),
               "grad": _("Temperature gradient (°C/m)"), "gusts": _("Wind gusts (km/h)"),
               "reconstructed": _(" (reconstructed)"), "measured_day": _(" (measured)"),
               "hs": _("Snow depth"), "hn": _("New snow"), "air": _("Air"), "to": _(" to "),
               "surf": _("Surface at night"), "est": _(" (est.)"), "g": _("Gradient"), "w": _("Gusts"),
               "lv": _("SLF level"), "what": _("What happened: "), "stack": _("Layers (bottom → top): ")},
    }

    est_note = (_("Before {date} the values are reconstructed from weather-model history (snow depth scaled to the "
                  "station, snow-surface temperature estimated from air temperature, cloud and wind). From then on they "
                  "are measured.", date=fd(date.fromisoformat(first_station), '%d %b')) if first_station else "")
    html = f"""
<section id=snowpack>
 <h2>{_("Snowpack this season (Schneedeckenaufbau)")}</h2>
 <p class=lead>{_("How this winter's [[snowpack|schneedecke]] was built, layer by layer, at the {name} [[IMIS station|imis]] "
   "({elev} m, flat ground). It shows which weather created weak layers and which made the snowpack stronger. "
   "{note} This is a <b>teaching model</b>, not a snow profile: real layers vary from slope to slope, and shady slopes "
   "are usually weaker than this flat site. For decisions, the SLF bulletin and a real profile count.",
   name=e(st['name']), elev=st['elev'], note=e(est_note))}</p>

 <div class=sp-now>
  <div><h3>{_("Today's snowpack")} <small>{e(_("{cm} cm at {elev} m", cm=f"{today['hs'] or 0:.0f}", elev=st['elev']))}</small></h3>
   <div class=prof><span class=surf>{_("surface")}</span>{profile}<span class=gnd>{_("ground")}</span></div></div>
  <div><h3>{_("Weak layers and warning signs")}</h3>{zones_html}
   {f"<div class=slfnow><b>{_('SLF today:')}</b> {e(slf_now['text'])}</div>" if slf_now else ''}</div>
 </div>

 <h3 class=sp-h>{_("The season so far")}</h3>
 <p class=small>{_("Each column is one day; colours show the layer types the model expects. Hover or tap a day for details. "
 "Rows below: air temperature (band, min–max) and the night-time snow-surface temperature (line, dashed where estimated); "
 "the [[temperature gradient|temperaturgradient]] (orange above {gf} °C/m: faceting, red above {gs}); "
 "wind gusts; and the SLF [[danger level|gefahrenstufe]].", gf=GRAD_FACET, gs=GRAD_STRONG)}</p>
 <div class=sp-legend>{legend}</div>
 <div class=sp-chart><svg id=spchart role=img aria-label="{_("Season snowpack layers and weather")}"></svg></div>
 <div id=spday class=spday></div>

 <h3 class=sp-h>{_("The season's story")}</h3>
 <ol class=story>{chapters}</ol>

 <h3 class=sp-h>{_("The rules behind it")}</h3>
 <div class=scroll><table class=rules><thead><tr><th>{_("Weather")}</th><th>{_("What forms")}</th><th>{_("Effect")}</th></tr></thead><tbody>{rules}</tbody></table></div>

 <details class=slfhist><summary>{_("What SLF wrote about the snowpack this season ({n} updates)", n=len(sp['slf']))}</summary><ol>{slf_hist}</ol></details>
</section>
<script id=spdata type="application/json">{json.dumps(chart).replace("</", "<\\/")}</script>
"""
    return links(html)


CSS = """
a.gl{color:inherit;text-decoration:underline dotted;text-underline-offset:3px}
.sp-now{display:grid;grid-template-columns:minmax(0,300px) minmax(0,1fr);gap:32px;margin:10px 0 8px}
@media(max-width:760px){.sp-now{grid-template-columns:1fr}}
.sp-now h3,.sp-h{font-size:20px;margin:0 0 10px}.sp-h{margin-top:30px}
.sp-now h3 small{font-weight:400;color:var(--mute);font-size:15px}
.prof{display:flex;flex-direction:column;border:2px solid var(--ink);border-radius:4px;overflow:hidden;position:relative}
.prof .surf,.prof .gnd{font-size:12px;color:var(--mute);text-align:center;background:var(--bg);padding:2px}
.prof .gnd{background:repeating-linear-gradient(45deg,#8a6d4b 0 4px,#a5865f 4px 8px);color:#fff}
.pl{display:flex;flex-direction:column;justify-content:center;padding:2px 10px;border-top:1px solid rgba(0,0,0,.15);overflow:hidden}
.dkv{display:flex;flex-wrap:wrap;gap:4px 18px;margin:4px 0 6px}.dkv span{display:flex;flex-direction:column}.dkv small{color:var(--mute);font-size:12px}
.pl span{font-weight:600;font-size:14px;line-height:1.2}.pl small{font-size:12px;color:inherit;opacity:.85}
.pl.weak{outline:3px dashed #e0115f;outline-offset:-3px}
.zone{background:var(--card);border-radius:8px;padding:12px 14px;margin-bottom:12px}
.zone h4{margin:0 0 4px;font:700 17px "Red Hat Display",sans-serif}.zone h4 small{font-weight:400;color:var(--mute);font-size:14px}
.zscore{margin:0 0 6px;color:var(--acc)}
.checks{list-style:none;padding:0;margin:0 0 6px}.checks li{margin:3px 0;font-size:15px}
.checks li.n{color:var(--mute)}.checks li b{display:inline-block;width:18px}.checks li.y b{color:var(--acc)}
.checks small{display:block;margin-left:18px}
.slfnow{font-size:15px;border-left:4px solid var(--ink);padding:4px 0 4px 12px;margin-top:10px}
.sp-legend{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:14px;margin:8px 0}
.sp-legend i{display:inline-block;width:14px;height:14px;border:1px solid rgba(0,0,0,.25);border-radius:2px;margin-right:6px;vertical-align:-2px}
.sp-chart{background:#fff;border-radius:6px;padding:6px 4px}
#spchart{width:100%;height:520px;display:block;touch-action:pan-y}
#spchart text{font:12px "Red Hat Text",sans-serif;fill:#4c5a78}
.spday{min-height:64px;background:var(--card);border-radius:6px;padding:10px 14px;margin-top:8px;font-size:15px}
.spday b{font-size:16px}
.story{list-style:none;padding:0;margin:0;display:grid;gap:10px}
.story li{display:grid;grid-template-columns:120px 112px minmax(0,1fr);gap:12px;align-items:start}
@media(max-width:700px){.story li{grid-template-columns:1fr auto}.story .cht{grid-column:1/-1}}
.chd{font-weight:600;font-size:15px}.chk{color:#fff;font-size:13px;font-weight:700;border-radius:999px;padding:2px 10px;justify-self:start}
.rules td{vertical-align:top}.rk{font-weight:600}.rk.weak{color:light-dark(#b0003a,#ff7aa6)}.rk.good{color:light-dark(#1d6b3a,#8fdca9)}
.slfhist{margin:24px 0}.slfhist ol{list-style:none;padding:0}.slfhist li{border-top:1px solid var(--line);padding:10px 0}
.slfhist p{margin:4px 0 0;max-width:80ch}
.lvchip{display:inline-block;min-width:30px;text-align:center;border-radius:4px;color:#111;font-weight:700;padding:0 6px}
.gloss{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:4px 28px;margin:0}
.gterm{border-top:1px solid var(--line);padding:10px 0;scroll-margin-top:72px}
.gterm:target{background:color-mix(in srgb,var(--acc) 12%,transparent)}
.gterm dt span{color:var(--mute)}.gterm dd{margin:4px 0 0;font-size:15px}
"""

JS = r"""
{
const SD=document.getElementById('spdata');if(SD){
const S=JSON.parse(SD.textContent);
const svg=document.getElementById('spchart'),box=document.getElementById('spday');
const NS='http://www.w3.org/2000/svg';
function el(n,a,t){const x=document.createElementNS(NS,n);for(const k in a)x.setAttribute(k,a[k]);if(t!=null)x.textContent=t;svg.appendChild(x);return x}
const D=S.d,n=D.length;let sel=n-1,geo=null;
const fmt=d=>new Date(d+'T12:00:00').toLocaleDateString(S.tx.locale,{day:'numeric',month:'short'});
function draw(){
  const W=svg.clientWidth,H=svg.clientHeight;if(!W)return;
  svg.setAttribute('viewBox',`0 0 ${W} ${H}`);svg.textContent='';
  const L=40,R=8,cw=(W-L-R)/n,x=i=>L+i*cw;
  const P={s:[8,210],t:[232,322],g:[342,392],w:[418,462],l:[476,490]};
  geo={L,cw};
  // layers
  const hmax=Math.max(50,...D.map(d=>d.hs||0))*1.08;
  const ys=v=>P.s[1]-(P.s[1]-P.s[0])*v/hmax;
  for(let v=0;v<=hmax;v+=hmax>150?50:25){el('line',{x1:L,x2:W-R,y1:ys(v),y2:ys(v),stroke:'#e3e8f0'});el('text',{x:L-5,y:ys(v)+4,'text-anchor':'end'},v)}
  el('text',{x:L,y:P.s[0]+4,'font-weight':700,fill:'#0b1f4b'},S.tx.layers);
  S.s.forEach((st,i)=>{let b=0;st.forEach(([k,t])=>{const y1=ys(b),y0=ys(b+t);el('rect',{x:x(i),y:y0,width:Math.max(1,cw+.4),height:Math.max(0,y1-y0),fill:S.types[k][1]});b+=t});
    if(st.length){el('line',{x1:x(i),x2:x(i)+cw,y1:ys(b),y2:ys(b),stroke:'#0b1f4b','stroke-width':1.5,'stroke-dasharray':D[i].src==='model'?'3 2':''})}});
  if(S.station_from){const i=D.findIndex(d=>d.date>=S.station_from);if(i>0){el('line',{x1:x(i),x2:x(i),y1:P.s[0],y2:P.l[1],stroke:'#0b1f4b','stroke-dasharray':'2 3'});el('text',{x:x(i)+4,y:P.s[0]+18,fill:'#0b1f4b'},S.tx.measured)}}
  // temperatures
  const tv=D.flatMap(d=>[d.tmin,d.tmax,d.tss]).filter(v=>v!=null);
  const tlo=Math.min(-25,...tv),thi=Math.max(5,...tv);
  const yt=v=>P.t[1]-(P.t[1]-P.t[0])*(v-tlo)/(thi-tlo);
  el('text',{x:L,y:P.t[0]-6,'font-weight':700,fill:'#0b1f4b'},S.tx.temp);
  [0,-10,-20].forEach(v=>{if(v>=tlo&&v<=thi){el('line',{x1:L,x2:W-R,y1:yt(v),y2:yt(v),stroke:v===0?'#9aa6bd':'#e3e8f0'});el('text',{x:L-5,y:yt(v)+4,'text-anchor':'end'},v)}});
  D.forEach((d,i)=>{if(d.tmin!=null&&d.tmax!=null)el('rect',{x:x(i)+cw*.15,y:yt(d.tmax),width:cw*.7,height:Math.max(1,yt(d.tmin)-yt(d.tmax)),fill:'#f2b3a0',opacity:.8})});
  for(let i=1;i<n;i++){const a=D[i-1],b=D[i];if(a.tss!=null&&b.tss!=null)el('line',{x1:x(i-1)+cw/2,x2:x(i)+cw/2,y1:yt(a.tss),y2:yt(b.tss),stroke:'#1f4fb5','stroke-width':2,'stroke-dasharray':b.est?'4 3':''})}
  // gradient
  const gmax=Math.max(40,...D.map(d=>d.g||0));const yg=v=>P.g[1]-(P.g[1]-P.g[0])*Math.min(v,gmax)/gmax;
  el('text',{x:L,y:P.g[0]-6,'font-weight':700,fill:'#0b1f4b'},S.tx.grad);
  D.forEach((d,i)=>{if(d.g!=null)el('rect',{x:x(i)+cw*.15,y:yg(d.g),width:cw*.7,height:P.g[1]-yg(d.g),fill:d.g>=S.gs?'#c8102e':d.g>=S.gf?'#f4a340':'#b9c4d6'})});
  el('line',{x1:L,x2:W-R,y1:yg(S.gf),y2:yg(S.gf),stroke:'#f4a340','stroke-dasharray':'4 3'});el('text',{x:L-5,y:yg(S.gf)+4,'text-anchor':'end'},S.gf);
  // wind
  const wmax=Math.max(60,...D.map(d=>d.w||0));const yw=v=>P.w[1]-(P.w[1]-P.w[0])*v/wmax;
  el('text',{x:L,y:P.w[0]-6,'font-weight':700,fill:'#0b1f4b'},S.tx.gusts);
  D.forEach((d,i)=>{if(d.w!=null)el('rect',{x:x(i)+cw*.15,y:yw(d.w),width:cw*.7,height:P.w[1]-yw(d.w),fill:d.w>=40?'#6b2fbf':'#c9bfe6'})});
  el('text',{x:L-5,y:yw(40)+4,'text-anchor':'end'},40);
  // SLF level
  el('text',{x:L-5,y:P.l[1]-2,'text-anchor':'end'},'SLF');
  D.forEach((d,i)=>{el('rect',{x:x(i),y:P.l[0],width:cw+.4,height:P.l[1]-P.l[0],fill:d.lv?S.lvc[d.lv]:'#eef1f6'})});
  // dates
  const every=Math.max(1,Math.ceil(56/cw));
  D.forEach((d,i)=>{if((n-1-i)%every===0)el('text',{x:x(i)+cw/2,y:P.l[1]+18,'text-anchor':'middle'},fmt(d.date))});
  // selection
  el('rect',{x:x(sel),y:P.s[0],width:Math.max(cw,2),height:P.l[1]-P.s[0],fill:'none',stroke:'#e0115f','stroke-width':2});
}
function info(i){
  const d=D[i],st=S.s[i];box.textContent='';
  const h=document.createElement('b');h.textContent=new Date(d.date+'T12:00:00').toLocaleDateString(S.tx.locale,{weekday:'short',day:'numeric',month:'long'})+(d.src==='model'?S.tx.reconstructed:S.tx.measured_day);box.appendChild(h);
  const p=document.createElement('div');
  const f=(v,u,dg=0)=>v==null?'–':v.toFixed(dg)+u;
  p.className='dkv';[[S.tx.hs,f(d.hs,' cm')],[S.tx.hn,f(d.hn,' cm')],[S.tx.air,f(d.tmin,'')+S.tx.to+f(d.tmax,' °C')],[S.tx.surf,f(d.tss,' °C')+(d.est?S.tx.est:'')],[S.tx.g,f(d.g,' °C/m')],[S.tx.w,f(d.w,' km/h')]].concat(d.lv?[[S.tx.lv,String(d.lv)]]:[]).forEach(([k,v])=>{const s=document.createElement('span'),l=document.createElement('small');l.textContent=k;s.append(l,v);p.appendChild(s)});
  box.appendChild(p);
  if(d.ev.length){const q=document.createElement('div');q.textContent=S.tx.what+d.ev.join('; ');box.appendChild(q)}
  if(st.length){const q=document.createElement('div');q.className='small';q.textContent=S.tx.stack+st.map(([k,t])=>S.types[k][0]+' '+t.toFixed(0)+' cm').join(', ');box.appendChild(q)}
}
function pick(ev){if(!geo)return;const r=svg.getBoundingClientRect();const i=Math.floor((ev.clientX-r.left-geo.L)/geo.cw);if(i>=0&&i<n&&i!==sel){sel=i;draw();info(i)}}
svg.addEventListener('pointermove',pick);svg.addEventListener('pointerdown',pick);
const spro=new ResizeObserver(draw);spro.observe(svg);draw();info(sel);
}}
"""
