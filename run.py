#!/usr/bin/env python3
"""Davos Klosters snow + avalanche outlook.

    python run.py            # fetch, compute, archive, write site/index.html (English) and site/de.html (German)
    python run.py --text     # also print a short summary to the terminal
"""

import argparse
import os
import sys
from pathlib import Path

from snowcast import avalanche, config, fetch, i18n, maps, patterns, report, snow, snowpack, store

OUT = Path(__file__).resolve().parent / "site" / "index.html"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", action="store_true", help="print a summary")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()

    raw, failed = {}, []
    for m in config.MODELS:
        try:
            raw[m["id"]] = fetch.fetch_ensemble(m["id"])
        except Exception as e:
            failed.append((m["name"], str(e)))
            print(f"warning: {m['name']}: {e}", file=sys.stderr)
    if not raw:
        sys.exit("no forecast data available")

    fc = snow.build(raw)
    pats = patterns.build(raw, fc["days"])
    i18n.set_lang("en")
    try:
        bulletin_en = fetch.fetch_bulletin("en")
        regions = avalanche.parse_bulletin(bulletin_en)
    except Exception as e:
        print(f"warning: SLF bulletin: {e}", file=sys.stderr)
        bulletin_en, regions = None, {}
    ind = avalanche.indicators(fc, pats, regions)
    run = store.save(fc, regions)
    regions_en, ind_en = regions, ind

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        frames = maps.build(out.parent, pats, fc["days"])
    except Exception as e:
        print(f"warning: weather maps: {e}", file=sys.stderr)
        try:
            frames = maps.previous(out.parent, os.environ.get("PAGES_URL"))
            print(f"weather maps: reused {len(frames)} maps from the previous update", file=sys.stderr)
        except Exception as e2:
            print(f"warning: no previous maps either: {e2}", file=sys.stderr)
            frames = []
    # one page per language; the numbers are the same, only the text differs
    for lang, path in (("en", out), ("de", out.parent / "de.html")):
        i18n.set_lang(lang)
        if lang == "en":
            regions, ind = regions_en, ind_en
        else:
            try:
                regions = avalanche.parse_bulletin(fetch.fetch_bulletin(lang))
            except Exception as e:
                print(f"warning: SLF bulletin ({lang}): {e}", file=sys.stderr)
                regions = avalanche.parse_bulletin(bulletin_en) if bulletin_en else {}
            ind = avalanche.indicators(fc, pats, regions)
        try:
            sp = snowpack.build(update=(lang == "en"))
        except Exception as e:
            print(f"warning: snowpack: {e}", file=sys.stderr)
            sp = None
        page = report.render(fc, pats, regions, ind, raw, failed, run, maps.localize(frames, lang), sp)
        path.write_text(page, encoding="utf-8")
        print(f"wrote {path}")
    i18n.set_lang("en")

    if args.text:
        print_summary(fc, pats, regions_en, ind_en)


def print_summary(fc, pats, regions, ind):
    for rid, r in regions.items():
        b = r["bulletin"]
        lv = b["max_level"]
        print(f"SLF {r['name']}: {avalanche.LEVEL_NAMES.get(lv, '?')} ({lv})")
    print()
    head = "day        " + "".join(f"{p['name'][:14]:>16}" for p in config.POINTS) + "  pattern"
    print(head)
    for d, day in enumerate(fc["days"]):
        cells = ""
        for p in config.POINTS:
            s = fc["points"][p["id"]]["daily"][d]
            cells += f"{'-':>16}" if not s else f"{s['p50']:5.0f} ({s['p10']:.0f}-{s['p90']:.0f}){'':>3}"[:16].rjust(16)
        pat = pats[d]
        pl = f"{patterns.PATTERNS[pat['dominant']]['label']} {pat['confidence']:.0%}" if pat else ""
        print(f"{day:%a %d %b} {cells}  {pl}  | snowpack: {ind[d]['level']}")


if __name__ == "__main__":
    main()
