"""Combine the three calendars into one event per day."""

from __future__ import annotations

import datetime as dt
import difflib
import re
import unicodedata
from dataclasses import dataclass

from .sources import CalendarDay, Celebration

CAL_TAG = {"new": "New", "trad": "Trad.", "hist": "Hist."}
CAL_HEADING = {
    "new": "Modern Roman Calendar ({variant})",
    "trad": "Traditional Roman Calendar (1962 Missal)",
    "hist": "Historical (Butler's Lives of the Saints)",
}
COLOR_EMOJI = {"white": "⚪", "red": "🔴", "green": "🟢", "purple": "🟣", "rose": "🌸", "black": "⚫", "gold": "🟡", "blue": "🔵"}
HIST_EMOJI = "📜"
# Linked from every event; build.py overrides it with --site-url.
SITE_URL = "https://drj-chantschool.github.io/combined-litcal/"

# ---------------------------------------------------------------- short titles ("St. Francis Xavier, P")

_ABBR = [
    (r"\bDoctors? of the Church\b", "D"), (r"\bPriests?\b", "P"), (r"\bBishops?\b", "B"), (r"\bMartyrs\b", "Mm"),
    (r"\bMartyr\b", "M"), (r"(?<!Blessed )\bVirgins?\b", "V"), (r"\bReligious\b", "Rel"), (r"\bAbbots?\b", "Ab"), (r"\bAbbess\b", "Abs"),
    (r"\bDeacons?\b", "Dn"), (r"\bApostles\b", "App"), (r"\bApostle\b", "Ap"), (r"\bEvangelist\b", "Ev"),
    (r"\bConfessors?\b", "C"), (r"\bWidow\b", "W"), (r"\bHermit\b", "H"), (r"\band\b", "&"),
]


def short_name(name: str) -> str:
    name = re.sub(r",\s*Patronal feast\s*day of .*$", "", name, flags=re.I)
    name = re.sub(r"^The ", "", name)
    name = re.sub(r"\bSaints\b", "Sts.", name)
    name = re.sub(r"\bSaint\b", "St.", name)
    name = re.sub(r"^Blessed\b", "Bl.", name)
    if "," in name:
        head, tail = name.split(",", 1)
        for pat, rep in _ABBR:
            tail = re.sub(pat, rep, tail)
        name = head + "," + re.sub(r"\s+", " ", tail)
    return name.strip()


def event_title(cal: str, day: CalendarDay) -> str:
    p = day.primary
    emoji = HIST_EMOJI if cal == "hist" else COLOR_EMOJI.get(p.color or "", "⚪")
    title = short_name(p.name) if cal == "new" else p.name
    if cal == "hist" and day.others:
        title += " & " + " & ".join(o.name for o in day.others)
    if p.rank and p.rank != "Commemoration":
        title += f" | {p.rank}"
    return f"{emoji} {title}"


# ---------------------------------------------------------------- saint matching across calendars

_STOP = set("""saint saints st sts ss s blessed bl the of and a an his her their companions companion priest priests bishop bishops
martyr martyrs virgin virgins doctor doctors church pope popes abbot abbots abbess confessor confessors widow widows religious
apostle apostles evangelist deacon deacons hermit monk nun founder king queen archbishop cardinal child others holy lord our
in at from feast commemoration memorial solemnity mother""".split())


def _tokens(name: str) -> list[str]:
    n = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    n = re.sub(r"[^a-z ]+", " ", n)
    return [t for t in n.split() if t not in _STOP and len(t) > 1]


def _tok_eq(a: str, b: str) -> bool:
    return a == b or (len(a) > 3 and len(b) > 3 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.8)


def same_celebration(a: str, b: str) -> bool:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return False
    small, big = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    return all(any(_tok_eq(s, t) for t in big) for s in small)


@dataclass
class SaintEntry:
    name: str
    cals: list[str]


def saints_list(days: dict[str, CalendarDay | None]) -> list[SaintEntry]:
    out: list[SaintEntry] = []
    for cal in ("new", "trad", "hist"):
        day = days.get(cal)
        if not day:
            continue
        for c in day.celebrations:
            if not c.fixed:
                continue
            for s in out:
                if same_celebration(s.name, c.name):
                    if cal not in s.cals:
                        s.cals.append(cal)
                    break
            else:
                out.append(SaintEntry(c.name, [cal]))
    return out


# ---------------------------------------------------------------- description

def _cel_line(c: Celebration) -> str:
    bits = [b for b in (c.rank, c.color) if b]
    return c.name + (f" ({', '.join(bits)})" if bits else "")


@dataclass
class DayEvent:
    date: dt.date
    title: str
    text: str
    url: str
    color: str | None


def readings_url(date: dt.date, variant_id: str) -> str:
    if variant_id == "us":
        return f"https://bible.usccb.org/bible/readings/{date:%m%d%y}.cfm"
    return f"https://universalis.com/{date:%Y%m%d}/mass.htm"


def _universal_lines(regional: CalendarDay, universal: CalendarDay | None) -> list[str]:
    """How the General Roman Calendar keeps the day, when a national calendar differs from it."""
    if not universal or [c.name for c in universal.celebrations] == [c.name for c in regional.celebrations]:
        return []
    lines = [f"General Roman Calendar: {_cel_line(universal.primary)}"]
    for o in universal.others:
        alt = "Opt. Memorial" in (o.rank, universal.primary.rank)
        lines.append(("  or: " if alt else "  also: ") + _cel_line(o))
    return lines


def compose(date: dt.date, precedence: str, variant_id: str, variant_label: str,
            days: dict[str, CalendarDay | None], universal: CalendarDay | None = None) -> DayEvent:
    order = [precedence] + [c for c in ("new", "trad", "hist") if c != precedence]
    lead = days.get(precedence) or next(days[c] for c in order if days.get(c))
    lead_cal = precedence if days.get(precedence) else next(c for c in order if days.get(c))
    title = event_title(lead_cal, lead)

    text: list[str] = []

    saints = saints_list(days)
    if saints:
        text.append("Saints & Non-Movable Feast Days")
        for s in saints:
            tags = ", ".join(CAL_TAG[c] for c in s.cals)
            text.append(f"• {s.name} ({tags})")

    for cal in order:
        day = days.get(cal)
        if not day:
            continue
        heading = CAL_HEADING[cal].format(variant=variant_label)
        text.append("")
        text.append(heading)
        lines = [_cel_line(day.primary)] if cal != "hist" else [c.name for c in day.celebrations]
        if cal != "hist":
            for o in day.others:
                alt = cal == "new" and "Opt. Memorial" in (o.rank, day.primary.rank)
                lines.append(("Or: " if alt else "Also: ") + _cel_line(o))
        if day.holy_day:
            lines.append("Holy Day of Obligation")
        if cal == "new":
            lines += _universal_lines(day, universal)
        for lab, ref in day.readings:
            lines.append(f"{lab}: {ref}")
        for ln in lines:
            text.append(ln)
        if day.reflection:
            text.append(f"Reflection: {day.reflection}")

    url = readings_url(date, variant_id)
    mm = f"https://www.missalemeum.com/en/{date:%Y-%m-%d}"
    text += ["", f"Daily Readings: {url}", f"1962 Propers: {mm}", f"About & subscribe: {SITE_URL}"]

    return DayEvent(date=date, title=title, text="\n".join(text), url=url,
                    color=None if lead_cal == "hist" else lead.primary.color)
