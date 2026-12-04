"""Minimal RFC 5545 writer for all-day events (no dependencies)."""

from __future__ import annotations

import datetime as dt
from typing import Iterable

from .compose import DayEvent

# RFC 7986 COLOR uses CSS3 color names
CSS_COLOR = {"white": "white", "red": "red", "green": "green", "purple": "purple", "rose": "pink", "black": "black",
             "gold": "gold", "blue": "blue"}


def _escape(v: str) -> str:
    return v.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\\n").replace("\n", "\\n")


def _fold(line: str) -> str:
    """Fold to 75 octets without splitting UTF-8 sequences."""
    out, cur, size = [], "", 0
    for ch in line:
        n = len(ch.encode("utf-8"))
        if size + n > 75:
            out.append(cur)
            cur, size = " ", 1
        cur += ch
        size += n
    out.append(cur)
    return "\r\n".join(out)


def calendar(events: Iterable[DayEvent], *, feed_id: str, name: str, description: str, stamp: dt.datetime) -> str:
    st = stamp.strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//combined-litcal//Combined Liturgical Calendar//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{_escape(name)}",
        f"NAME:{_escape(name)}",
        f"X-WR-CALDESC:{_escape(description)}",
        f"DESCRIPTION:{_escape(description)}",
        "REFRESH-INTERVAL;VALUE=DURATION:P1D",
        "X-PUBLISHED-TTL:P1D",
    ]
    for e in events:
        lines += [
            "BEGIN:VEVENT",
            f"UID:{e.date:%Y%m%d}-{feed_id}@combined-litcal",
            f"DTSTAMP:{st}",
            f"DTSTART;VALUE=DATE:{e.date:%Y%m%d}",
            f"DTEND;VALUE=DATE:{e.date + dt.timedelta(days=1):%Y%m%d}",
            f"SUMMARY:{_escape(e.title)}",
            f"DESCRIPTION:{_escape(e.text)}",
            f"URL:{e.url}",
            "TRANSP:TRANSPARENT",
            "X-MICROSOFT-CDO-BUSYSTATUS:FREE",
            "CLASS:PUBLIC",
        ]
        if e.color in CSS_COLOR:
            lines.append(f"COLOR:{CSS_COLOR[e.color]}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(ln) for ln in lines) + "\r\n"
