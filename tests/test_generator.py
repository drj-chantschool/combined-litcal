import datetime as dt
import json
import unittest
from pathlib import Path

from generator.compose import same_celebration, short_name
from generator.ics import _fold
from generator.sources import load_historical

ROOT = Path(__file__).resolve().parent.parent


class TestGenerator(unittest.TestCase):
    def test_butler_covers_every_day(self):
        days = json.loads((ROOT / "data" / "butler.json").read_text(encoding="utf-8"))["days"]
        self.assertEqual(len(days), 366)
        for year in (2027, 2028):  # common and leap year
            hist = load_historical(year)
            self.assertEqual(len(hist), 366 if year == 2028 else 365)
        self.assertIn("Oswald", " ".join(c.name for c in load_historical(2027)[dt.date(2027, 2, 28)].celebrations))

    def test_short_name(self):
        self.assertEqual(short_name("Saint Francis Xavier, Priest"), "St. Francis Xavier, P")
        self.assertEqual(short_name("Saint Agnes, Virgin and Martyr"), "St. Agnes, V & M")
        self.assertEqual(short_name("Saints Joachim and Anne, Parents of the Blessed Virgin Mary"),
                         "Sts. Joachim and Anne, Parents of the Blessed Virgin Mary")

    def test_matching(self):
        self.assertTrue(same_celebration("Saint Francis Xavier, Priest", "St. Francis Xavier"))
        self.assertTrue(same_celebration("Saint Blase, Bishop and Martyr", "St. Blaise"))
        self.assertFalse(same_celebration("St. John Damascene", "St. John of Capistrano"))

    def test_event_links_to_site(self):
        from generator import compose as c
        day = load_historical(2027)[dt.date(2027, 12, 3)]
        ev = c.compose(dt.date(2027, 12, 3), "hist", "us", "USA", {"new": None, "trad": None, "hist": day})
        self.assertIn(f"About & subscribe: {c.SITE_URL}", ev.text)

    def test_local_1962_feasts(self):
        from generator.sources import CalendarDay, Celebration, add_local_traditional
        d = dt.date(2026, 12, 12)
        trad = {d: CalendarDay(primary=Celebration("Saturday after II Sunday of Advent", "III Class", "purple"))}
        us = add_local_traditional(trad, "us")[d]
        self.assertEqual([c.name for c in us.others], ["Our Lady of Guadalupe"])
        self.assertTrue(us.others[0].fixed)
        self.assertEqual(add_local_traditional(trad, "general")[d].others, [])

    def test_fold_respects_octets(self):
        line = "SUMMARY:" + "⚪ St. Francis Xavier " * 20
        for part in _fold(line).split("\r\n"):
            self.assertLessEqual(len(part.encode("utf-8")), 75)


if __name__ == "__main__":
    unittest.main()
