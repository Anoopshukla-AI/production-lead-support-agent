import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import lead_system
from lead_system import IST, categorize, daily_report, process_rows

NOW = datetime(2026, 12, 27, 9, 0, tzinfo=IST)


def row(name="Priya", contact="priya@example.com", volume="", note="",
        source="form", score="", status="New", extra=None):
    base = ["2026-12-27 08:00:00 IST", name, contact, "Clinic", volume, note,
            source, score, "", status, ""]
    return base + (extra or [])


class CategorizeTest(unittest.TestCase):
    def test_volume_bands(self):
        self.assertEqual(categorize(row(volume="Over 1,000") + [""] * 5)[0], "Hot")
        self.assertEqual(categorize(row(volume="200 to 1,000") + [""] * 5)[0], "Hot")
        self.assertEqual(categorize(row(volume="50 to 200") + [""] * 5)[0], "Warm")
        self.assertEqual(categorize(row(volume="Under 50") + [""] * 5)[0], "Warm")


class ProcessRowsTest(unittest.TestCase):
    def test_name_containing_test_substring_is_not_a_test_row(self):
        _, leads = process_rows([row(name="Latest Fitness")], now=NOW)
        self.assertFalse(leads[0]["test"])
        _, leads = process_rows([row(name="TEST Lead")], now=NOW)
        self.assertTrue(leads[0]["test"])

    def test_manual_assignment_ack_and_due_survive_daily_run(self):
        extra = ["Warm", "Meera", "Ack sent 2026-12-27 by hand",
                 "2026-12-30 10:00 IST", "2026-12-27 08:30 IST"]
        updates, leads = process_rows([row(extra=extra)], now=NOW)
        self.assertEqual(leads[0]["assigned"], "Meera")
        self.assertEqual(leads[0]["ack"], "Ack sent 2026-12-27 by hand")
        self.assertEqual(updates[0][3], "2026-12-30 10:00 IST")
        self.assertFalse(leads[0]["overdue"])

    def test_pipeline_states_in_report(self):
        rows = [row(contact="a@example.com", score="90"),
                row(contact="b@example.com", status="Booked"),
                row(contact="c@example.com", status="Lost")]
        _, leads = process_rows(rows, now=NOW)
        self.assertEqual([l["pipeline_state"] for l in leads],
                         ["OWNER_REVIEW", "CONVERTED", "LOST"])
        text, _ = daily_report(leads, now=NOW)
        self.assertIn("Pipeline:", text)
        self.assertIn("CONVERTED", text)

    def test_salespeople_never_empty(self):
        self.assertTrue(lead_system.SALESPEOPLE)


if __name__ == "__main__":
    unittest.main()
