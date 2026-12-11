"""SQLite archive of every forecast and bulletin, for checking accuracy later.

Comparing archived forecasts against what SLF later reports as measured new
snow is how the model biases for this valley get learned (next stage).
"""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "archive.sqlite"

SCHEMA = """
create table if not exists forecast (
  run_utc text, point text, model text, day text,
  p10 real, p50 real, p90 real, prob_json text,
  primary key (run_utc, point, model, day)
);
create table if not exists bulletin (
  bulletin_id text, region text, fetched_utc text, valid_start text, valid_end text,
  max_level integer, json text,
  primary key (bulletin_id, region)
);
create table if not exists observed_new_snow (
  region text, period_start text, period_end text, elev integer, cm real,
  primary key (region, period_start, elev)
);
"""


def save(fc, regions):
    DB.parent.mkdir(parents=True, exist_ok=True)
    run = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA)
    rows = []
    for pid, p in fc["points"].items():
        for d, day in enumerate(fc["days"]):
            s = p["daily"][d]
            if s:
                rows.append((run, pid, "blend", day.isoformat(), s["p10"], s["p50"], s["p90"],
                             json.dumps(s["prob"])))
            for m, meds in p["model_medians"].items():
                if meds[d] is not None:
                    rows.append((run, pid, m, day.isoformat(), None, meds[d], None, None))
    con.executemany("insert or replace into forecast values (?,?,?,?,?,?,?,?)", rows)
    for rid, r in regions.items():
        b = r["bulletin"]
        con.execute("insert or replace into bulletin values (?,?,?,?,?,?,?)",
                    (b["id"], rid, run, b["start"].isoformat(), b["end"].isoformat(),
                     b["max_level"], json.dumps(b, default=str)))
        for o in b["observed_new_snow"]:
            con.execute("insert or replace into observed_new_snow values (?,?,?,?,?)",
                        (rid, o["start"], o["end"], o["elev"], o["cm"]))
    con.commit()
    con.close()
    return run
