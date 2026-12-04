"""Build every feed, the yearly downloads and the GitHub Pages site into an output folder.

    python -m generator.build --out _site [--years 2026-2029] [--cache .cache]
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import shutil
from pathlib import Path

from . import compose as compose_mod
from . import ics
from .compose import compose
from .sources import ROOT, add_local_traditional, load_historical, load_modern, load_traditional

PRECEDENCES = {
    "new": "Modern (Novus Ordo) names the day",
    "trad": "Traditional (1962) names the day",
    "hist": "Historical (Butler's Lives) names the day",
}
# Modern calendar variants offered by the Liturgical Calendar API in English.
VARIANTS = {
    "general": {"label": "General Roman Calendar", "nation": None, "locale": "en"},
    "us": {"label": "USA", "nation": "US", "locale": "en_US"},
    "ca": {"label": "Canada", "nation": "CA", "locale": "en_CA"},
}
PREC_SHORT = {"new": "Modern", "trad": "1962", "hist": "Butler's"}


def feed_id(prec: str, variant: str) -> str:
    return f"{prec}-{variant}"


def feed_name(prec: str, variant: str) -> str:
    return f"Saints & Feast Days ({PREC_SHORT[prec]} · {VARIANTS[variant]['label']})"


FEED_DESC = ("One event per day combining the modern Roman calendar (New), the 1962 traditional calendar (Trad.) "
             "and Butler's Lives of the Saints (Hist.).")


def parse_years(s: str | None) -> list[int]:
    if not s:
        y = dt.date.today().year
        return list(range(y - 1, y + 3))
    a, _, b = s.partition("-")
    return list(range(int(a), int(b or a) + 1))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="_site", type=Path)
    ap.add_argument("--years", help="years to build, e.g. 2026-2029 (default: last year through two years ahead)")
    ap.add_argument("--cache", type=Path, help="cache API responses here (for local development)")
    ap.add_argument("--site-url", default=compose_mod.SITE_URL, help="site address linked from every event")
    args = ap.parse_args(argv)

    compose_mod.SITE_URL = args.site_url
    years = parse_years(args.years)
    # Subscription feeds: last year, this year and next (keeps them small enough for Google Calendar).
    # Yearly downloads: every built year.
    this = dt.date.today().year
    feed_years = [y for y in years if this - 1 <= y <= this + 1] or years[:3]
    out: Path = args.out
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(ROOT / "site", out)
    stamp = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)

    trad, hist = {}, {}
    for y in years:
        trad.update(load_traditional(y, args.cache))
        hist.update(load_historical(y))

    manifest = {"generated": stamp.isoformat(), "years": years,
                "feed_years": feed_years, "precedences": PRECEDENCES,
                "variants": {k: v["label"] for k, v in VARIANTS.items()}, "feeds": {}}

    def load_variant(v):
        cal = {}
        for y in years:
            cal.update(load_modern(y, v["nation"], v["locale"], args.cache))
        return cal

    general = load_variant(VARIANTS["general"])  # national feeds also note the universal observance

    for vid, v in VARIANTS.items():
        modern = general if vid == "general" else load_variant(v)
        universal = {} if vid == "general" else general
        trad_v = add_local_traditional(trad, vid)
        dates = sorted(set(modern) | set(trad) | set(hist))

        # raw per-day data for developers / the site preview
        for y in years:
            rows = []
            for d in (x for x in dates if x.year == y):
                days = {"new": modern.get(d), "trad": trad_v.get(d), "hist": hist.get(d)}
                rows.append({
                    "date": d.isoformat(),
                    **{cal: _day_json(day) for cal, day in days.items()},
                    **({"universal": _day_json(universal.get(d))} if universal else {}),
                    "titles": {p: compose(d, p, vid, v["label"], days).title for p in PRECEDENCES},
                })
            p = out / "data" / f"{y}-{vid}.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")

        for prec in PRECEDENCES:
            fid = feed_id(prec, vid)
            events = [compose(d, prec, vid, v["label"], {"new": modern.get(d), "trad": trad_v.get(d), "hist": hist.get(d)},
                              universal.get(d))
                      for d in dates]
            name = feed_name(prec, vid)
            feed_events = [e for e in events if e.date.year in feed_years]
            _write(out / "feeds" / f"{fid}.ics", ics.calendar(feed_events, feed_id=fid, name=name, description=FEED_DESC, stamp=stamp))
            files = {}
            for y in years:
                ev_y = [e for e in events if e.date.year == y]
                _write(out / "downloads" / str(y) / f"{fid}.ics",
                       ics.calendar(ev_y, feed_id=fid, name=f"{name} {y}", description=FEED_DESC, stamp=stamp))
                _write(out / "downloads" / str(y) / f"{fid}.csv", _csv(ev_y))
                files[y] = {"ics": f"downloads/{y}/{fid}.ics", "csv": f"downloads/{y}/{fid}.csv", "json": f"data/{y}-{vid}.json"}
            manifest["feeds"][fid] = {"name": name, "precedence": prec, "variant": vid, "feed": f"feeds/{fid}.ics", "years": files}

    _write(out / "feeds.json", json.dumps(manifest, indent=1))
    print(f"built {len(manifest['feeds'])} feeds for {years[0]}–{years[-1]} into {out}")


def _day_json(day):
    if not day:
        return None
    return {
        "celebrations": [{"name": c.name, "rank": c.rank, "color": c.color, "fixed": c.fixed} for c in day.celebrations],
        **({"readings": dict(day.readings)} if day.readings else {}),
        **({"reflection": day.reflection} if day.reflection else {}),
        **({"holy_day_of_obligation": True} if day.holy_day else {}),
    }


def _csv(events) -> str:
    """Google Calendar / Outlook CSV import format."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["Subject", "Start Date", "End Date", "All Day Event", "Description", "Private"])
    for e in events:
        w.writerow([e.title, e.date.strftime("%m/%d/%Y"), e.date.strftime("%m/%d/%Y"), "True", e.text, "False"])
    return "﻿" + buf.getvalue()  # BOM so Excel reads UTF-8 (emoji) correctly


def _write(p: Path, s: str):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(s, encoding="utf-8", newline="")


if __name__ == "__main__":
    main()
