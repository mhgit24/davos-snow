"""App-style layout: separate pages with a tab bar, a Today overview of cards,
and explanations moved into pop-up info sheets."""

import re
from datetime import date
from html import escape as e

from . import avalanche as av
from . import config
from . import i18n
from .colors import ink_on
from .i18n import _, fd, nbsp
from .patterns import PATTERNS

PAGES = [
    ("today", "Today", "M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z"),
    ("snow", "Snow", "M12 2v20M4.9 6.5l14.2 11M19.1 6.5L4.9 17.5M9 3.5l3 2.5 3-2.5M9 20.5l3-2.5 3 2.5"),
    ("avalanche", "Avalanche", "M12 3l10 18H2zM12 10v5M12 18v.5"),
    ("snowpack", "Snowpack", "M3 7h18M3 12h18M3 17h18M3 4v16h18V4z"),
    ("weather", "Weather", "M7 18a4 4 0 0 1-.5-8A6 6 0 0 1 18 9a4.5 4.5 0 0 1-.5 9z"),
    ("learn", "Learn", "M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2zM4 21V5M8 7h8"),
]

# one-line summaries shown under each section title; the long text moves into the ⓘ sheet
SUBTITLES = {
    "avalanche": "The official SLF bulletin for Davos and Klosters.",
    "indicators": "How the next days' weather stresses the snowpack.",
    "safer": "What the snowpack needs to calm down. An interpretation aid, not an SLF product.",
    "snowpack": "How this winter's layers were built at Weissfluhjoch, 2536 m.",
    "maps": "Europe every 12 hours for the next 7 days, with an explanation for Davos.",
    "elevation": "Median new snow per day, and the chance of at least 10 cm.",
    "patterns": "How the 102 ECMWF ensemble members classify the flow each day.",
    "snowline": "The height where rain turns into snow.",
    "models": "How much each model expects at Weissfluhjoch.",
    "glossary": "Snow and avalanche terms, German and English. Tap any underlined word on the site to see its meaning.",
}


def icon(path, size=22):
    return (f"<svg width={size} height={size} viewBox='0 0 24 24' fill=none stroke=currentColor stroke-width=1.8 "
            f"stroke-linecap=round stroke-linejoin=round aria-hidden=true><path d='{path}'/></svg>")


class Tips:
    def __init__(self):
        self.items = []

    def add(self, title, html):
        tid = f"tip{len(self.items)}"
        self.items.append(f"<template id={tid}><h3>{e(title)}</h3>{html}</template>")
        return tid

    def button(self, title, html, label=None):
        tid = self.add(title, html)
        label = label or _("How to read this")
        return f"<button class=howto data-tip={tid}>{icon('M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM12 16v-4M12 8h.01', 16)}{e(label)}</button>"

    def html(self):
        return "".join(self.items)


def tipify(section, tips, title_hint=""):
    """Move a section's lead and small explanatory paragraphs into info sheets."""
    m = re.search(r"<section id=([\w-]+)>", section)
    sid = m.group(1) if m else ""
    h2 = re.search(r"<h2>(.*?)</h2>", section, re.S)
    title = re.sub(r"<[^>]+>", "", h2.group(1)) if h2 else title_hint
    lead = re.search(r"<p class=lead>(.*?)</p>", section, re.S)
    if lead and h2:
        tid = tips.add(title, f"<p>{lead.group(1)}</p>")
        sub = _(SUBTITLES[sid]) if sid in SUBTITLES else ""
        section = section.replace(lead.group(0), f"<p class=sub2>{sub}</p>" if sub else "", 1)
        section = section.replace(h2.group(0),
                                  f"<div class=sh><h2>{h2.group(1)}</h2><button class=info data-tip={tid} "
                                  f"aria-label='{e(_("About: {title}", title=title))}'>{icon('M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM12 16v-4M12 8h.01', 18)}</button></div>", 1)
    elif h2 and sid in SUBTITLES:
        section = section.replace(h2.group(0), h2.group(0) + f"<p class=sub2>{_(SUBTITLES[sid])}</p>", 1)

    def small(mm):
        return tips.button(title, f"<p>{mm.group(1)}</p>")
    return re.sub(r"<p class=small>(.*?)</p>", small, section, flags=re.S)


# ---------------------------------------------------------------- Today page

def lvl_chip(lv, sub="", big=False):
    if not lv:
        return ""
    return (f"<span class='lv{' big' if big else ''}' style='--lv:{av.LEVEL_COLORS[lv]}'>{lv}{e(sub)}</span>")


def today_page(ctx, tips):
    fc, pats, regions, sp = ctx["fc"], ctx["pats"], ctx["regions"], ctx["sp"]
    days = ctx["days"]
    summit = fc["points"][config.SUMMIT]
    village = fc["points"][config.VILLAGE]

    # --- hero
    figs = []
    for label, s in ((f"{ctx['span']}, {summit['meta']['name']}", summit["windows"]["72h"]),
                     (f"{ctx['span']}, {village['meta']['name']}", village["windows"]["72h"]),
                     (_("7 days, {name}", name=summit['meta']['name']), summit["windows"]["7d"])):
        if s:
            likely = _("likely range {lo}–{hi} cm", lo=f"{s['p10']:.0f}", hi=f"{s['p90']:.0f}")
            figs.append(f"<div class=hfig><b>{s['p50']:.0f}<small> cm</small></b><span>{e(label)}</span>"
                        f"<em>{e(nbsp(likely))}</em></div>")
    top_lv = max([r["bulletin"]["max_level"] or 0 for r in regions.values()] + [0]) if regions else 0
    if top_lv:
        figs.append(f"<div class=hfig><b><i class=hlv style='background:{av.LEVEL_COLORS[top_lv]}'>{top_lv}</i></b>"
                    f"<span>{_('SLF avalanche danger')}</span><em>{e(_('{level}, Davos Klosters regions', level=_(av.LEVEL_NAMES[top_lv])))}</em></div>")
    hero = f"""
<div class=hero><div class=wrap>
 <p class=kick>{e(_("Davos Klosters snow & avalanche outlook. Updated {when}", when=fd(ctx['now'], '%a %d %b %Y, %H:%M')))}</p>
 <h1>{e(nbsp(ctx['headline']))}</h1>
 <p class=hsub>{e(nbsp(ctx['sub']))}</p>
 <div class=hfigs>{''.join(figs)}</div>
</div></div>"""

    # --- red flags
    flags = ctx["flags"]
    if flags:
        fl = "".join(f"<li>{e(t)}</li>" for _, t in flags)
        head = (_("{n} red flags in the next 7 days", n=len(flags)) if len(flags) > 1
                else _("1 red flag in the next 7 days"))
        flag_html = (f"<a class='flag red' href=#avalanche-safer><b>{head}</b><ul>{fl}</ul>"
                     f"<span class=more>{_('Details')} →</span></a>")
    else:
        flag_html = f"<a class='flag ok' href=#avalanche-safer><b>{_('No red flags in the next 7 days')}</b></a>"

    # --- avalanche card
    top = max(regions.values(), key=lambda r: r["bulletin"]["max_level"] or 0) if regions else None
    if top:
        b = top["bulletin"]
        lv = b["max_level"]
        sub = next((r["sub"] for r in b["ratings"] if r["level"] == lv), "")
        probs = "".join(f"<li>{e(p['type'])} <small>{e(_('above {m} m', m=p['lower']).replace(' m', chr(160) + 'm') if p['lower'] else '')}</small></li>"
                        for p in b["problems"])
        quiet = next((r for r in ctx["check"] if r["quiet"] >= 2), None)
        calm = (_("New-snow problem settling from about <b>{day}</b> (2 quiet days).", day=fd(quiet['day'], '%a %d %b'))
                if quiet else _("No 2 quiet days in a row in the next week."))
        av_card = f"""
<a class=card href=#avalanche><div class=ch>{icon(PAGES[2][2])}<h2>{_("Avalanche danger")}</h2></div>
 <div class=avrow>{lvl_chip(lv, sub, True)}<div><b>{e(_(av.LEVEL_NAMES[lv]))}</b><ul class=plist>{probs}</ul></div></div>
 <p class=cnote>{calm}</p><span class=more>{_("Bulletin and outlook")} →</span></a>"""
    else:
        av_card = f"<a class=card href=#avalanche><div class=ch><h2>{_('Avalanche danger')}</h2></div><p>{_('Bulletin not available.')}</p></a>"

    # --- snow card: next 7 days at the summit
    bars = []
    mx = max([summit["daily"][d]["p90"] for d in range(min(7, len(days))) if summit["daily"][d]] + [10])
    for d in range(min(7, len(days))):
        s = summit["daily"][d]
        p = pats[d] if d < len(pats) else None
        if not s:
            continue
        col = PATTERNS[p["dominant"]]["color"] if p else "var(--snow)"
        bars.append(f"<div class=sb><span class=sv>{s['p50']:.0f}</span><i style='height:{max(3, s['p50'] / mx * 100):.0f}%;"
                    f"background:{col}'></i><span class=sd>{fd(days[d], '%a')}</span></div>")
    snow_card = f"""
<a class=card href=#snow><div class=ch>{icon(PAGES[1][2])}<h2>{_("New snow, next 7 days")}</h2></div>
 <p class=cnote>{_("Median cm per day at Weissfluhjoch. Colour = weather pattern.")}</p>
 <div class=sbars>{''.join(bars)}</div><span class=more>{_("Forecast by elevation")} →</span></a>"""

    # --- snowpack card
    if sp and sp.get("weak"):
        z = sorted(sp["weak"], key=lambda z: (-z["score"], z["depth"]))[0]
        hs = sp["days"][-1].get("hs") or 0
        sp_card = f"""
<a class=card href=#snowpack><div class=ch>{icon(PAGES[3][2])}<h2>{_("Snowpack")}</h2></div>
 <div class=kv><b>{hs:.0f} cm</b><span>{_("snow depth at Weissfluhjoch")}</span></div>
 <div class=kv><b>{z['depth']:.0f} cm</b><span>{_("depth of the main weak layer")}</span></div>
 <div class=kv><b class=warn>{z['score']}/5</b><span>{_("warning signs")}</span></div>
 <p class=cnote>{e(_("{label}, buried since {date}.", label=z['label'], date=fd(date.fromisoformat(z['buried_on']), '%d %b')))}</p>
 <span class=more>{_("Season layers")} →</span></a>"""
    else:
        sp_card = (f"<a class=card href=#snowpack><div class=ch>{icon(PAGES[3][2])}<h2>{_('Snowpack')}</h2></div>"
                   f"<p class=cnote>{_('No buried weak layer in the model.')}</p><span class=more>{_('Season layers')} →</span></a>")

    # --- weather card: pattern sequence
    chips = []
    for d in range(min(7, len(days), len(pats))):
        p = pats[d]
        if p:
            chips.append(f"<span class=pc style='--c:{PATTERNS[p['dominant']]['color']};--t:{ink_on(PATTERNS[p['dominant']]['color'])}'><b>{fd(days[d], '%a')}</b>"
                         f"{e(_(PATTERNS[p['dominant']]['label']).split(' (')[0])}</span>")
    wx_card = f"""
<a class=card href=#weather><div class=ch>{icon(PAGES[4][2])}<h2>{_("Weather pattern")}</h2></div>
 <div class=pcs>{''.join(chips)}</div><span class=more>{_("Weather maps")} →</span></a>"""

    learn_card = f"""
<a class='card learn' href=#learn><div class=ch>{icon(PAGES[5][2])}<h2>{_("New to this?")}</h2></div>
 <p class=cnote>{_("Snow and avalanche basics, the rules behind weak layers, and how this site works.")}</p>
 <span class=more>{_("Learn")} →</span></a>"""

    return f"""{hero}<div class=wrap>{flag_html}
<div class=cards>{av_card}{snow_card}{sp_card}{wx_card}{learn_card}</div>
<p class=disc>{_("A personal forecasting tool, not an official product. For avalanche decisions, follow the SLF bulletin.")}</p></div>"""


# ---------------------------------------------------------------- assembly

def assemble(ctx, sec):
    tips = Tips()
    T = lambda k: tipify(sec[k], tips) if sec.get(k) else ""
    pages = {
        "today": today_page(ctx, tips),
        "snow": (f"<div class=wrap><div class=ptitle><h1>{_('Snow forecast')}</h1>"
                 f"{tips.button(_('Snow chart'), '<p>' + _('Bar: median new snow per day (half the model runs expect more, half less). Thin line: the range from the drier 10 % to the wetter 10 % of model runs. Colour: the weather pattern that day. Choose another point with the menu.') + '</p>')}</div>"
                 f"<div class=panel>{sec['chart']}</div>{T('elevation')}{T('snowline')}{T('models')}</div>"),
        "avalanche": (f"<div class=wrap><div class=ptitle><h1>{_('Avalanche')}</h1></div>"
                      f"<div class=seg role=tablist><a href=#avalanche>{_('Bulletin')}</a><a href=#avalanche-safer>{_('Getting safer?')}</a>"
                      f"<a href=#avalanche-loading>{_('Coming days')}</a></div>"
                      f"<div class=sub-page data-sub=avalanche>{T('avalanche')}</div>"
                      f"<div class=sub-page data-sub=avalanche-safer>{T('safer')}</div>"
                      f"<div class=sub-page data-sub=avalanche-loading>{T('indicators')}</div></div>"),
        "snowpack": f"<div class=wrap>{T('snowpack')}</div>",
        "weather": f"<div class=wrap>{T('maps')}{T('patterns')}</div>",
        "learn": f"<div class=wrap>{sec['rules']}{T('glossary')}{sec['method']}</div>",
    }
    tabs = "".join(f"<a href=#{k} data-page={k}>{icon(p)}<span>{_(lbl)}</span></a>" for k, lbl, p in PAGES)
    langs = "".join(f"<a href={href} hreflang={code} lang={code} data-lang={code}"
                    f"{' aria-current=true' if code == i18n.LANG else ''} title='{name}'>{code.upper()}</a>"
                    for code, href, name in (("en", "index.html", "English"), ("de", "de.html", "Deutsch")))
    body = f"""
<header class=bar><div class=wrap><nav class=lang aria-label="{_('Language')}">{langs}</nav>
 <a class=brand href=#today>{icon('M2 20l7-12 4 6 3-4 6 10z', 24)}<span>Davos Klosters<b>{_('Snow outlook')}</b></span></a>
 <nav class=tabs aria-label="{_('Sections')}">{tabs}</nav></div></header>
<main>{''.join(f"<div class=page id=p-{k} data-page={k}>{v}</div>" for k, v in pages.items())}</main>
<nav class=bottom aria-label="{_('Sections')}">{tabs}</nav>
<div id=sheet class=sheet hidden><div class=sback data-close></div><div class=sbox role=dialog aria-modal=true aria-labelledby=sht>
 <button class=sclose data-close aria-label="{_('Close')}">×</button><div id=sbody></div></div></div>
{tips.html()}"""
    return body


CSS = """
.bar{color:var(--ink);padding:0}.tabs{position:static;background:none;border:0}.bottom{border-bottom:0;top:auto}
:root{--page:light-dark(#f3f5f9,#0a1220);--panel:light-dark(#ffffff,#121c2f);--shadow:0 1px 2px rgba(11,31,75,.06),0 6px 20px rgba(11,31,75,.06)}
body{background:var(--page)}
.bar{position:sticky;top:0;z-index:20;background:color-mix(in srgb,var(--panel) 85%,transparent);backdrop-filter:blur(10px);border-bottom:1px solid var(--line)}
.bar .wrap{display:flex;align-items:center;gap:20px;min-height:60px}
.brand{display:flex;align-items:center;gap:10px;color:var(--ink);text-decoration:none;flex:none}
.lang{display:flex;flex:none;padding:3px;border-radius:999px;background:var(--card);border:1px solid var(--line)}
.lang a{display:grid;place-items:center;min-width:40px;min-height:32px;padding:0 8px;border-radius:999px;color:var(--mute);text-decoration:none;font-weight:700;font-size:13px;letter-spacing:.02em}
.lang a[aria-current=true]{background:var(--ink);color:var(--panel)}.lang a:hover{color:var(--ink)}.lang a[aria-current=true]:hover{color:var(--panel)}
@media(max-width:820px){.bar .wrap{gap:12px}}
.brand span{display:flex;flex-direction:column;font-size:12px;line-height:1.2;color:var(--mute)}.brand b{font:700 17px "Red Hat Display",sans-serif;color:var(--ink)}
.tabs{display:flex;gap:4px;margin-left:auto;overflow-x:auto}
.tabs a{display:flex;align-items:center;gap:6px;padding:8px 12px;border-radius:999px;color:var(--mute);text-decoration:none;font-weight:600;font-size:15px;white-space:nowrap}
.tabs a[aria-current=page]{background:var(--ink);color:var(--panel)}
.tabs a:hover{color:var(--ink)}
.bottom{display:none}
@media(max-width:820px){
 .tabs{display:none}
 .bottom{display:grid;grid-template-columns:repeat(6,1fr);position:fixed;bottom:0;left:0;right:0;z-index:20;background:var(--panel);border-top:1px solid var(--line);padding-bottom:env(safe-area-inset-bottom)}
 .bottom a{display:flex;flex-direction:column;align-items:center;gap:2px;padding:8px 0 6px;font-size:11px;font-weight:600;color:var(--mute);text-decoration:none;min-height:54px}
 .bottom a[aria-current=page]{color:var(--snow)}
 body{padding-bottom:70px}
}
.page{display:none}.page.on{display:block}
.page>.wrap{padding-top:20px;padding-bottom:40px}
.hero{background:var(--band);color:#fff;padding:26px 0 30px}
.hero h1{font-size:clamp(28px,4.2vw,46px);max-width:22ch}.hsub{color:#dbe4f7;margin:10px 0 18px;font-size:17px}
.hfigs{display:flex;flex-wrap:wrap;gap:12px}
.hfig{display:flex;flex-direction:column;background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.14);border-radius:14px;padding:12px 16px;min-width:160px;flex:1}
.hfig b{font:700 36px/1 "Red Hat Display",sans-serif}.hfig b small{font-size:16px;color:#b8c6e6}.hfig span{font-weight:600;margin-top:6px}.hlv{font-style:normal;display:inline-grid;place-items:center;width:44px;height:36px;border-radius:8px;color:#111}.hfig em{font-style:normal;color:#b8c6e6;font-size:14px}
.flag{display:block;border-radius:14px;padding:14px 18px;margin:-18px 0 18px;position:relative;text-decoration:none;box-shadow:var(--shadow)}
.flag.red{background:#c8102e;color:#fff}.flag.ok{background:light-dark(#e3f4e1,#173a26);color:var(--ink)}
.flag .more{color:inherit;text-decoration:underline}.flag ul{margin:6px 0 0;padding-left:20px}.flag li{margin:3px 0}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:16px}
.card{display:flex;flex-direction:column;gap:10px;background:var(--panel);border-radius:16px;padding:18px;box-shadow:var(--shadow);color:var(--ink);text-decoration:none;border:1px solid transparent;transition:border-color .15s,transform .15s}
.card:hover{border-color:var(--line);transform:translateY(-1px)}
.card.learn{background:light-dark(#eaf1fb,#14223a)}
.ch{display:flex;align-items:center;gap:10px}.ch h2{font-size:19px;margin:0}.ch svg{color:var(--snow)}
.more{margin-top:auto;font-weight:600;color:var(--snow);font-size:15px}
.cnote{margin:0;color:var(--mute);font-size:15px}.cnote b{color:var(--ink)}
.lv{display:inline-grid;place-items:center;min-width:34px;height:34px;padding:0 6px;border-radius:8px;background:var(--lv);color:#111;font:700 20px "Red Hat Display",sans-serif}
.lv.big{min-width:64px;height:64px;font-size:34px;border-radius:12px}
.avrow{display:flex;gap:14px;align-items:center}.plist{margin:2px 0 0;padding-left:18px;font-size:15px}
.sbars{display:grid;grid-template-columns:repeat(7,1fr);gap:6px;height:130px;align-items:end}
.sb{display:flex;flex-direction:column;align-items:center;height:100%;justify-content:flex-end}
.sb i{width:70%;border-radius:4px 4px 0 0;display:block}.sv{font-weight:700;font-size:14px}.sd{font-size:12px;color:var(--mute)}
.kv{display:flex;align-items:baseline;gap:10px}.kv b{font:700 24px "Red Hat Display",sans-serif;min-width:80px}.kv span{color:var(--mute);font-size:15px}
.kv b.warn{color:var(--acc)}
.pcs{display:flex;flex-wrap:wrap;gap:6px}
.pc{display:inline-flex;gap:6px;align-items:center;border-radius:999px;padding:3px 10px 3px 4px;background:color-mix(in srgb,var(--c) 18%,transparent);font-size:13px}
.pc b{background:var(--c);color:var(--t,#fff);border-radius:999px;padding:1px 8px;font-size:12px}
.disc{color:var(--mute);font-size:14px;margin-top:22px}
.ptitle{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:12px}.ptitle h1{font-size:clamp(28px,3.4vw,38px)}
.panel,main section{background:var(--panel);border-radius:16px;padding:18px clamp(14px,2.4vw,24px);box-shadow:var(--shadow);margin-bottom:16px;border:0}
main section:last-child{border:0}
.sh{display:flex;align-items:center;gap:10px}.sh h2{margin:0}
.sub2{color:var(--mute);margin:4px 0 14px}
button.info{min-width:28px;min-height:28px;width:28px;height:28px;padding:0;border-radius:50%;display:inline-grid;place-items:center;background:var(--card);border:1px solid var(--line);color:var(--snow);flex:none}
button.howto{display:inline-flex;align-items:center;gap:6px;min-height:36px;padding:0 12px;border-radius:999px;font-size:14px;font-weight:600;background:var(--card);border:1px solid var(--line);color:var(--snow);margin:4px 0 12px}
.seg{display:flex;gap:4px;background:var(--card);border-radius:999px;padding:4px;margin:0 0 16px;width:fit-content;max-width:100%;overflow-x:auto}
.seg a{padding:8px 14px;border-radius:999px;text-decoration:none;color:var(--mute);font-weight:600;font-size:15px;white-space:nowrap}
.seg a[aria-current=true]{background:var(--panel);color:var(--ink);box-shadow:var(--shadow)}
.sub-page{display:none}.sub-page.on{display:block}
.chartbox{background:none;padding:0}.chartbar{color:var(--mute)}
#chart text{fill:light-dark(#4c5a78,#9fb0cc)}
.sheet{position:fixed;inset:0;z-index:50;display:flex;align-items:flex-end;justify-content:center}
.sheet[hidden]{display:none}
.sback{position:absolute;inset:0;background:rgba(5,12,28,.45)}
.sbox{position:relative;background:var(--panel);color:var(--ink);width:min(620px,100%);max-height:80vh;overflow:auto;border-radius:18px 18px 0 0;padding:22px 22px calc(22px + env(safe-area-inset-bottom));box-shadow:0 -10px 40px rgba(0,0,0,.2)}
@media(min-width:821px){.sheet{align-items:center}.sbox{border-radius:18px}}
.sbox h3{font-size:21px;margin:0 36px 10px 0}.sbox p{margin:0 0 10px}
.sclose{position:absolute;top:10px;right:10px;width:40px;height:40px;min-width:40px;padding:0;border-radius:50%;font-size:24px;line-height:1}
.sbox .gt{color:var(--mute);margin-top:-6px}
.sbox .glink{font-size:14px}
"""

JS = r"""
{
const pages=[...document.querySelectorAll('.page')],links=[...document.querySelectorAll('[data-page]')].filter(a=>a.tagName==='A');
function route(){
  let h=location.hash.slice(1)||'today',sub=null;
  if(h.startsWith('avalanche'))sub=h;
  let pg=pages.find(p=>p.dataset.page===h.split('-')[0]);
  let target=null;
  if(!pg){target=document.getElementById(h);pg=target?target.closest('.page'):pages[0]}
  pages.forEach(p=>p.classList.toggle('on',p===pg));
  links.forEach(a=>a.setAttribute('aria-current',a.dataset.page===pg.dataset.page?'page':'false'));
  const subs=[...pg.querySelectorAll('.sub-page')];
  if(subs.length){
    if(target){const sp=target.closest('.sub-page');if(sp)sub=sp.dataset.sub}
    if(!subs.some(s=>s.dataset.sub===sub))sub=subs[0].dataset.sub;
    subs.forEach(s=>s.classList.toggle('on',s.dataset.sub===sub));
    pg.querySelectorAll('.seg a').forEach(a=>a.setAttribute('aria-current',a.getAttribute('href')==='#'+sub?'true':'false'));
  }
  if(target)target.scrollIntoView();else window.scrollTo(0,0);
}
window.addEventListener('hashchange',route);route();
// language: remember the choice and keep the current page when switching
const here=document.documentElement.lang;
let saved=null;try{saved=localStorage.getItem('lang')}catch(e){}
const other=document.querySelector('.lang a[data-lang]:not([data-lang="'+here+'"])');
if(saved&&saved!==here&&other){location.replace(other.getAttribute('href')+location.hash)}
document.querySelectorAll('.lang a').forEach(a=>a.addEventListener('click',ev=>{
  try{localStorage.setItem('lang',a.dataset.lang)}catch(e){}
  if(a.dataset.lang===here){ev.preventDefault();return}
  ev.preventDefault();location.href=a.getAttribute('href')+location.hash}));
// info sheets
const sheet=document.getElementById('sheet'),sbody=document.getElementById('sbody');let last=null;
function open(html){sbody.innerHTML=html;const h=sbody.querySelector('h3');if(h)h.id='sht';sheet.hidden=false;last=document.activeElement;sheet.querySelector('.sclose').focus()}
function close(){sheet.hidden=true;if(last)last.focus()}
document.addEventListener('click',ev=>{
  const t=ev.target.closest('[data-tip]');
  if(t){ev.preventDefault();open(document.getElementById(t.dataset.tip).innerHTML);return}
  const g=ev.target.closest('a.gl');
  if(g){const term=document.getElementById(g.getAttribute('href').slice(1));if(term){ev.preventDefault();
    const dt=term.querySelector('dt'),dd=term.querySelector('dd');
    open('<h3>'+dt.querySelector('b').innerHTML+'</h3><p class=gt>'+(dt.querySelector('span')?dt.querySelector('span').innerHTML:'')+'</p><p>'+dd.innerHTML+'</p><p class=glink><a href="#glossary" data-close>%GLINK%</a></p>');return}}
  if(ev.target.closest('[data-close]'))close();
});
document.addEventListener('keydown',ev=>{if(ev.key==='Escape'&&!sheet.hidden)close()});
}
"""

CSS += """
@media(min-width:1000px){
 .viewer{display:grid;grid-template-columns:minmax(0,1.7fr) minmax(0,1fr);gap:0 22px;align-items:start}
 .viewer .vbar,.viewer .vtime{grid-column:1/-1}
 .viewer .mapwrap{grid-column:1;grid-row:3/span 3}
 .viewer .vtext{grid-column:2;grid-row:3;margin-top:0}
 .viewer>.howto{grid-column:2;grid-row:4;justify-self:start}
}
"""
