# Davos Klosters snow & avalanche outlook

A personal forecasting tool that turns professional weather-model ensembles into
snow probabilities for Davos Klosters, and puts them next to the official SLF
avalanche bulletin (the one the White Risk app shows).

## What it produces

An app-style site with six pages (Today, Snow, Avalanche, Snowpack, Weather, Learn).
Today is a summary of cards; explanations sit behind ⓘ / "How to read this" buttons, and
underlined terms open their glossary entry in a pop-up.

`site/index.html`, a single self-contained dashboard with:

- **Headline**: new snow over the next 3 days and the next 7 days at Weissfluhjoch
  and in Davos, plus the current SLF danger level.
- **Daily new-snow chart** per point (median bar, 10–90 % range, coloured by the
  weather pattern).
- **Official SLF bulletin** for Davos, Southern and Northern Prättigau (Klosters)
  and Western Silvretta: danger level, avalanche problems, aspects, elevations,
  snowpack and tendency.
- **What the coming weather does to the snowpack**: day-by-day warning signs from
  the forecast. These are critical new-snow amount, wind slabs and the slopes they
  load, warming, and rain on snow. They are not danger levels.
- **Weather maps of Europe**, every 12 hours for the next 7 days (ECMWF ensemble
  average): 500 hPa height, surface isobars with H/L centres, 12 h precipitation,
  dots where the models disagree. Each map has an automatic explanation of what it
  means for Davos, plus a guide to what each weather pattern looks like on the map.
- **Snowpack this season (Schneedeckenaufbau)** at Weissfluhjoch: a layer model that
  follows every snowfall through the winter and records what happened to its surface
  (faceting from a strong temperature gradient, surface hoar, crusts, wind slabs).
  It shows today's simplified profile, the weak layers with a 5-point threshold check,
  a season chart (layers, temperatures, gradient, wind, SLF danger level), the season's
  story in plain language, and SLF's own snowpack descriptions through the season.
  Data: SLF IMIS station WFJ2 (measured, archived from 5 Dec 2026 on), SLF bulletins,
  and model history for the time before (reconstructed, marked as such).
- **What would make it safer**: red-flag banner for the 7-day forecast (new critical
  load, rain on the snowpack, first sunny day after a storm, return of Nordstau), a daily
  calming checklist for the new-snow / wind-slab problem with a quiet-day counter, the
  status of the persistent weak layer (depth, gradient, days since loading, time since
  burial), and signals of improvement. An interpretation aid, not an SLF product.
- **Glossary** of snow and avalanche terms (German and English).
- **New snow by elevation and day**: Klosters 1190 m, Davos 1560 m,
  Jakobshorn 2590 m and Weissfluhjoch 2660 m, with the chance of 10+ cm.
- **Large-scale weather pattern** per day (Nordstau, westerly, southern flow,
  föhn, east, high pressure), from how the 102 ECMWF ensemble members split.
- **Snow line** and **model agreement** tables.

Every run is archived in `data/archive.sqlite`: the forecasts, the bulletins and
the new snow that SLF measured. This is the base for the next stage, which corrects
the models for this valley.

## Run it

```bash
pip install -r requirements.txt
```

```bash
python run.py --text
```

Then open `site/index.html`. Responses are cached for 3 hours in `data/cache/`.

## Run it automatically (GitHub)

1. Push this folder to a GitHub repository.
2. In the repository, open Settings → Pages → Source and choose "GitHub Actions".
3. The workflow `.github/workflows/update.yml` runs 4 times a day. It rebuilds the
   page, publishes it to GitHub Pages and commits the archive.
   You can also start it manually from the Actions tab.

## Data sources

- Forecasts: [Open-Meteo](https://open-meteo.com) ensemble API (CC BY 4.0), using
  MeteoSwiss ICON-CH1/CH2-EPS, DWD ICON-EPS, ECMWF IFS and AIFS ENS, and NOAA GEFS.
  The free tier is for non-commercial use.
- Avalanche bulletin: SLF, `aws.slf.ch/api/bulletin/caaml`.

## Code layout

| File | Purpose |
|---|---|
| `snowcast/config.py` | Points, models, weights, SLF regions |
| `snowcast/fetch.py` | HTTP with retries and cache |
| `snowcast/snow.py` | Rain/snow split, snow density, daily totals, weighted blend, snow line |
| `snowcast/patterns.py` | Weather-pattern classification |
| `snowcast/avalanche.py` | SLF bulletin parsing and forecast warning signs |
| `snowcast/store.py` | SQLite archive |
| `snowcast/maps.py` | Europe weather maps and their explanations |
| `snowcast/geo.json` | Coastlines and borders (Natural Earth, public domain) |
| `snowcast/snowpack.py` | Season data (IMIS, SLF bulletins, model history) and the layer model |
| `snowcast/snowreport.py` | Snowpack section and glossary |
| `snowcast/safer.py` | 'What would make it safer' section |
| `snowcast/layout.py` | Pages, tab bar, Today overview, info pop-ups |
| `snowcast/colors.py` | Picks readable text colour on coloured backgrounds |
| `snowcast/report.py` | HTML dashboard |
| `snowcast/i18n.py` | Language switch, German dates and compass points |
| `snowcast/de.py` | All German texts, keyed by the English text |
| `tools/check_i18n.py` | Lists English texts that have no German yet |

## German version

Every update writes two pages: `site/index.html` (English) and `site/de.html` (German). The EN / DE switch at the top left moves between them, keeps the page you are on and remembers your choice. The SLF bulletin comes in SLF's own German.

When you change or add English text, add the German in `snowcast/de.py` and run `python tools/check_i18n.py`: it names every text that is still missing. Text without German shows in English.

## Next steps

1. **Bias correction.** After a few weeks of archive, compare forecasts with the
   new snow SLF measured, then scale each model per elevation.
2. **More IMIS stations.** Add shady and sunny sites (e.g. Gatschiefer, Hanengretji)
   to compare how the snowpack differs by aspect and elevation.
3. **Pattern climatology.** Use ERA5 history to learn what each weather pattern
   really delivers to Davos.
4. **Alerts.** Send a push or email notification when P(≥30 cm in 3 days) crosses
   a threshold.

This is a personal forecasting tool. For avalanche decisions, follow the SLF
bulletin and the conditions on the ground.
