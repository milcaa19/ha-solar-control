import importlib.util
import pathlib
import sys
import unittest
from datetime import datetime, timezone

spec = importlib.util.spec_from_file_location(
    "planner", pathlib.Path(__file__).parent.parent / "custom_components/solar_control/planner.py")
p = importlib.util.module_from_spec(spec)
sys.modules["planner"] = p
spec.loader.exec_module(p)

H = 3600.0


def hourly(prices, start=0.0):
    return [(start + i * H, start + (i + 1) * H, v) for i, v in enumerate(prices)]


class PlannerTest(unittest.TestCase):
    def test_picks_cheapest_hours(self):
        slots = hourly([5, 1, 4, 2, 9, 3])
        # 2 kWh at 1 kW = 2 h, window 0..6h
        chosen = p.select_slots(0, 6 * H, 2.0, 1000, slots)
        self.assertEqual(chosen, [(1 * H, 2 * H), (3 * H, 4 * H)])

    def test_known_prices_preferred_over_unknown_future(self):
        slots = hourly([5, 5])  # prices known for the first 2 h only, departure at 5 h
        chosen = p.select_slots(0, 5 * H, 1.0, 1000, slots)  # needs 1 h
        self.assertEqual(len(chosen), 1)
        self.assertLess(chosen[0][1], 2 * H + 1)  # inside the known window

    def test_unknown_future_filled_last_minute(self):
        slots = hourly([5, 5])
        chosen = p.select_slots(0, 5 * H, 3.0, 1000, slots)  # 3 h: 2 known + 1 from the unknown part
        self.assertEqual(sum(e - s for s, e in chosen), 3 * H)
        self.assertEqual(chosen[-1], (4 * H, 5 * H))  # the unknown hour is the last one before departure

    def test_no_prices_means_just_before_departure(self):
        chosen = p.select_slots(0, 10 * H, 3.0, 1000, [])
        self.assertEqual(chosen, [(7 * H, 10 * H)])

    def test_cannot_make_it_charges_whole_window(self):
        chosen = p.select_slots(0, 2 * H, 10.0, 1000, hourly([1, 2]))
        self.assertEqual(sum(e - s for s, e in chosen), 2 * H)
        self.assertTrue(p.active_in(0, chosen))

    def test_past_departure_or_no_energy(self):
        self.assertEqual(p.select_slots(10, 5, 1, 1000, []), [])
        self.assertEqual(p.select_slots(0, 5 * H, 0, 1000, []), [])

    def test_parse_nordpool_like(self):
        d = datetime(2026, 12, 15, 0, tzinfo=timezone.utc)
        attrs = {"raw_today": [{"start": d.isoformat(), "end": "2026-12-15T01:00:00+00:00", "value": 2.5}],
                 "raw_tomorrow": []}
        s = p.parse_prices(attrs, d.timestamp())
        self.assertEqual(s, [(d.timestamp(), d.timestamp() + H, 2.5)])

    def test_parse_number_lists_hourly_and_quarter(self):
        s = p.parse_prices({"today": list(range(24)), "tomorrow": list(range(24))}, 0.0)
        self.assertEqual(len(s), 48)
        self.assertEqual(s[24][0], 86400.0)
        q = p.parse_prices({"today": [1.0] * 96}, 0.0)
        self.assertEqual(q[1][0], 900.0)


if __name__ == "__main__":
    unittest.main()
