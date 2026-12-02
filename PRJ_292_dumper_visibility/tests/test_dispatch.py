import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dispatch import build_recommendation


def reading(dumper_id, status, fill, connected=1):
    return {
        "dumper_id": dumper_id,
        "status": status,
        "fill_percent": fill,
        "connected": connected,
        "weight_kg": fill * 600,
        "confidence": 0.95,
        "ts": 0,
    }


class TestDispatchRecommendation(unittest.TestCase):
    def test_picks_highest_fill_optimal_as_next(self):
        readings = [
            reading("A", "OPTIMAL", 80),
            reading("B", "OPTIMAL", 92),
            reading("C", "UNDER_LOADED", 40),
        ]
        rec = build_recommendation(readings)
        self.assertEqual(rec["next_to_dispatch"], "B")

    def test_flags_overloaded_for_correction(self):
        readings = [reading("A", "OVERLOADED", 105), reading("B", "OPTIMAL", 70)]
        rec = build_recommendation(readings)
        self.assertIn("A", rec["hold_for_correction"])

    def test_no_next_to_dispatch_when_none_optimal(self):
        readings = [reading("A", "EMPTY", 0), reading("B", "UNDER_LOADED", 30)]
        rec = build_recommendation(readings)
        self.assertIsNone(rec["next_to_dispatch"])

    def test_offline_dumpers_excluded_from_queue(self):
        readings = [reading("A", "OPTIMAL", 80, connected=0), reading("B", "OPTIMAL", 70, connected=1)]
        rec = build_recommendation(readings)
        self.assertNotIn("A", rec["priority_queue"])
        self.assertIn("B", rec["priority_queue"])
        self.assertEqual(rec["fleet_counts"]["offline"], 1)


if __name__ == "__main__":
    unittest.main()
