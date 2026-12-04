"""Fetch and normalize the three calendars.

Every source is turned into a mapping ``{datetime.date: CalendarDay}``.

* modern ("New")  - Liturgical Calendar API (https://github.com/Liturgical-Calendar/LiturgicalCalendarAPI)
* traditional ("Trad.") - Missale Meum API, 1962 Roman Missal (https://github.com/mmolenda/missalemeum)
* historical ("Hist.") - Butler's Lives of the Saints, bundled in data/butler.json
"""

from __future__ import annotations

import datetime as dt
import json
import re
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
USER_AGENT = "combined-litcal/1.0 (+ics generator)"

LITCAL_BASE = "https://litcal.johnromanodorazio.com/api/dev"
MISSALEMEUM_BASE = "https://www.missalemeum.com"


@dataclass
class Celebration:
    name: str
    rank: str | None = None
    color: str | None = None  # normalized: white red green purple rose black gold blue
    fixed: bool = False  # sanctoral / non-movable (listed under "Saints & Feast Days")
    note: str | None = None


@dataclass
class CalendarDay:
    primary: Celebration
    others: list[Celebration] = field(default_factory=list)  # optional memorials, commemorations, ...
    readings: list[tuple[str, str]] = field(default_factory=list)
    reflection: str | None = None
    holy_day: bool = False

    @property
    def celebrations(self) -> list[Celebration]:
        return [self.primary, *self.others]


# --------------------------------------------------------------------------- http

def fetch_json(url: str, cache_dir: Path | None, headers: dict | None = None, retries: int = 4):
    cache_file = None
    if cache_dir:
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file = cache_dir / (re.sub(r"[^A-Za-z0-9]+", "_", url).strip("_") + ".json")
        if cache_file.exists():
            return json.loads(cache_file.read_text(encoding="utf-8"))
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json", **(headers or {})})
    last = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read().decode("utf-8"))
            if cache_file:
                cache_file.write_text(json.dumps(data), encoding="utf-8")
            return data
        except Exception as e:  # noqa: BLE001 - retry anything network-ish
            last = e
            time.sleep(2 ** attempt * 2)
    raise RuntimeError(f"failed to fetch {url}: {last}")


# --------------------------------------------------------------------------- modern

LITCAL_COLORS = {"white": "white", "red": "red", "green": "green", "purple": "purple", "rose": "rose", "pink": "rose"}
LITCAL_SOLEMN_KEYS = {"Easter", "EasterVigil", "Pentecost", "Ascension", "Trinity", "CorpusChristi", "Epiphany", "Christmas"}
LITCAL_GRADE_LABEL = {0: None, 1: "Commemoration", 2: "Opt. Memorial", 3: "Memorial", 4: "Feast", 5: "Feast", 6: "Solemnity", 7: None}


def _litcal_rank(e: dict) -> str | None:
    g = e["grade"]
    if g == 7 and e["event_key"] in LITCAL_SOLEMN_KEYS:
        return "Solemnity"
    if e.get("type") == "mobile" and e.get("day_of_the_week_iso8601") == 7 and g >= 5 and e["event_key"] not in LITCAL_SOLEMN_KEYS:
        return "Sunday"
    return LITCAL_GRADE_LABEL.get(g)


def _litcal_readings(r) -> list[tuple[str, str]]:
    if not isinstance(r, dict) or any(not isinstance(v, str) for v in r.values()):
        return []
    labels = [("first_reading", "First Reading"), ("responsorial_psalm", "Psalm"), ("second_reading", "Second Reading"), ("gospel", "Gospel")]
    return [(lab, r[k].replace("|", " or ")) for k, lab in labels if r.get(k)]


def _precedence(e: dict) -> int:
    # A "commemoration" (grade 1: an impeded memorial in a privileged season) never outranks the weekday.
    return -1 if e["grade"] == 1 else e["grade"]


def litcal_url(nation: str | None, year: int, locale: str) -> str:
    path = f"/calendar/nation/{nation}/{year}" if nation else f"/calendar/{year}"
    return LITCAL_BASE + path + "?" + urllib.parse.urlencode({"year_type": "CIVIL", "locale": locale})


def load_modern(year: int, nation: str | None, locale: str, cache_dir: Path | None) -> dict[dt.date, CalendarDay]:
    data = fetch_json(litcal_url(nation, year, locale), cache_dir, {"Accept-Language": locale.replace("_", "-")})
    hdo = {k for k, v in (data.get("settings", {}).get("holydays_of_obligation") or {}).items() if v}
    by_day: dict[dt.date, list[dict]] = {}
    for e in data["litcal"]:
        if e.get("is_vigil_mass"):
            continue
        d = dt.date.fromisoformat(e["date"][:10])
        if d.year != year:
            continue
        by_day.setdefault(d, []).append(e)

    out = {}
    for d, events in by_day.items():
        events.sort(key=_precedence, reverse=True)  # stable: API order kept on ties
        cels = []
        for e in events:
            cels.append(Celebration(
                name=re.sub(r"^\[\s*[A-Z]{2,3}\s*\]\s*", "", e["name"]),
                rank=_litcal_rank(e),
                color=LITCAL_COLORS.get((e.get("color") or ["white"])[0]),
                fixed=e.get("type") == "fixed",
            ))
        main = events[0]
        # Prefer the weekday's readings (what most parishes and the USCCB page use) over an optional memorial's.
        readings = next((r for e in events if e["grade"] == 0 and (r := _litcal_readings(e.get("readings")))), None) \
            or _litcal_readings(main.get("readings"))
        out[d] = CalendarDay(
            primary=cels[0],
            others=cels[1:],
            readings=readings,
            holy_day=main["event_key"] in hdo and d.isoweekday() != 7,
        )
    return out


# --------------------------------------------------------------------------- traditional (1962)

MM_COLORS = {"w": "white", "r": "red", "g": "green", "v": "purple", "p": "rose", "b": "black"}
MM_CLASS = {1: "I Class", 2: "II Class", 3: "III Class", 4: "IV Class"}
_TEMPORAL = re.compile(r"\b(Sunday|Feria|Ember|Octave|Week|Vigil|Ash Wednesday|Holy (Thursday|Saturday)|Good Friday|"
                       r"after (Easter|Pentecost|Epiphany|the Ascension)|Rogation|Mass of the B)", re.I)
_SANCTORAL = re.compile(r"^(Sts?\.|Ss\.|Saint|Bl\.|Blessed )|Blessed Virgin|B\. ?V\. ?M|Our Lady|Immaculate|Nativity|Annunciation|"
                        r"Assumption|Purification|Circumcision|Christmas|Transfiguration|Exaltation|Holy Cross|All Saints|All Souls|"
                        r"Dedication|Chair of|Conversion of|Beheading|Archangel|Guardian Angels|Holy Innocents|Holy Name of Mary|"
                        r"Precious Blood|Expectation|Visitation|Seven Sorrows|Holy Rosary|Maternity|Queenship|Stigmata|Finding|"
                        r"Apparition|Commemoration", re.I)


def _mm_is_fixed(title: str, tags: list[str]) -> bool:
    if title.startswith("Feria") or "Mass of the B" in title:
        return False
    if tags:
        return True  # a sanctoral feast displacing a temporal day
    return bool(_SANCTORAL.search(title)) and not _TEMPORAL.search(title)


def load_traditional(year: int, cache_dir: Path | None) -> dict[dt.date, CalendarDay]:
    data = fetch_json(f"{MISSALEMEUM_BASE}/en/api/v5/calendar/{year}", cache_dir)
    out = {}
    for e in data:
        d = dt.date.fromisoformat(e["id"])
        title = e["title"].strip()
        tags = e.get("tags") or []
        if title == "Feria" and tags:
            title = tags[0]
        rank = MM_CLASS.get(e.get("rank"))
        if title.startswith("Feria") and e.get("rank") == 4:
            rank = None
        primary = Celebration(
            name=title,
            rank=rank,
            color=MM_COLORS.get((e.get("colors") or ["w"])[0]),
            fixed=_mm_is_fixed(e["title"], [t for t in tags if t != title]),
        )
        others = [
            Celebration(name=c["title"].strip(), rank="Commemoration", fixed=c["id"].startswith("sancti:"))
            for c in e.get("commemorations") or []
        ]
        out[d] = CalendarDay(primary=primary, others=others)
    return out


# --------------------------------------------------------------------------- historical (Butler)

def add_local_traditional(trad: dict[dt.date, CalendarDay], variant: str) -> dict[dt.date, CalendarDay]:
    """Add the 1962 feasts kept only in this variant's country (data/trad_local.json) as extra celebrations."""
    local = json.loads((ROOT / "data" / "trad_local.json").read_text(encoding="utf-8")).get(variant, {})
    label = {"us": "USA", "ca": "Canada"}.get(variant, variant)
    out = dict(trad)
    for d, day in trad.items():
        extra = local.get(f"{d.month:02d}-{d.day:02d}")
        if extra:
            out[d] = replace(day, others=[*day.others, *(
                Celebration(name=x["name"], rank=", ".join(filter(None, [x.get("class"), f"local feast in the {label}"])), color=x.get("color"), fixed=True)
                for x in extra)])
    return out


def load_historical(year: int) -> dict[dt.date, CalendarDay]:
    days = json.loads((ROOT / "data" / "butler.json").read_text(encoding="utf-8"))["days"]
    out = {}
    d = dt.date(year, 1, 1)
    while d.year == year:
        entries = list(days[f"{d.month:02d}-{d.day:02d}"])
        if (d.month, d.day) == (2, 28) and (d + dt.timedelta(days=1)).month == 3:
            entries += days["02-29"]  # keep the Feb 29 saint in common years
        cels = [Celebration(name=x["title"], fixed=True) for x in entries]
        refl = " ".join(x["reflection"] for x in entries if x.get("reflection")) or None
        out[d] = CalendarDay(primary=cels[0], others=cels[1:], reflection=refl)
        d += dt.timedelta(days=1)
    return out
