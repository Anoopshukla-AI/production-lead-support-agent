import sys
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from lead_engine import (LeadStore, can_transition, compute_metrics, dedupe_key,
                         load_verticals, pipeline_state, qualify, retry_delays)

NOW = datetime(2026, 12, 27, 3, 35, tzinfo=timezone.utc)


class QualifyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.verticals = load_verticals()

    def test_each_vertical_has_its_own_questions(self):
        asks = {name: [q["id"] for q in v["questions"]]
                for name, v in self.verticals.items()}
        self.assertEqual(asks["fitness_coach"], ["goal", "budget", "timeline"])
        self.assertEqual(asks["real_estate"], ["intent", "budget", "timeline"])
        self.assertEqual(asks["recruitment"], ["need", "roles", "timeline"])

    def test_hot_lead_gets_slots_cold_lead_does_not(self):
        hot = qualify(self.verticals, "fitness_coach",
                      {"goal": "calls", "budget": "over_50k_inr", "timeline": "this_week"})
        self.assertEqual((hot["score"], hot["segment"]), (100, "Hot"))
        self.assertTrue(hot["slots"])
        cold = qualify(self.verticals, "real_estate",
                       {"intent": "checking_prices", "budget": "not_decided",
                        "timeline": "no_timeline"})
        self.assertEqual(cold["segment"], "Cold")
        self.assertEqual(cold["slots"], [])

    def test_unknown_answer_scores_zero_not_guessed(self):
        result = qualify(self.verticals, "recruitment", {"need": "whatever"})
        self.assertEqual(result["score"], 0)


class DedupeTest(unittest.TestCase):
    def test_concurrent_duplicate_creates_one_lead(self):
        store = LeadStore()
        results = []
        threads = [threading.Thread(
            target=lambda: results.append(store.upsert(
                "coach-a", {"contact": "+91 98110 12345", "source": "WhatsApp"}, NOW)))
            for _ in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sum(1 for _, created in results if created), 1)
        self.assertEqual(len({lead_id for lead_id, _ in results}), 1)

    def test_tenants_do_not_merge_or_see_each_other(self):
        store = LeadStore()
        lead = {"contact": "same@person.com", "source": "form"}
        a, _ = store.upsert("tenant-a", lead, NOW)
        b, created = store.upsert("tenant-b", lead, NOW)
        self.assertTrue(created)
        self.assertNotEqual(a, b)
        self.assertEqual(len(store.leads_for("tenant-a")), 1)
        self.assertEqual(store.leads_for("tenant-b")[0]["lead_id"], b)


class MetricsTest(unittest.TestCase):
    def test_metrics_count_only_recorded_events(self):
        leads = [{"segment": "Hot"}, {"segment": "Cold"}]
        events = [
            {"kind": "captured", "lead_id": "1", "at": NOW},
            {"kind": "first_reply", "lead_id": "1", "at": NOW + timedelta(seconds=60)},
            {"kind": "booked", "lead_id": "1"},
            {"kind": "no_show", "lead_id": "1"},
            {"kind": "follow_up_sent", "lead_id": "2"},
            {"kind": "follow_up_sent", "lead_id": "2"},
            {"kind": "follow_up_converted", "lead_id": "2"},
        ]
        m = compute_metrics(leads, events)
        self.assertEqual(m["leads_captured"], 2)
        self.assertEqual(m["qualified_hot_warm"], 1)
        self.assertEqual(m["median_first_reply_seconds"], 60)
        self.assertEqual(m["no_show_rate"], 1.0)
        self.assertEqual(m["follow_up_conversion"], 0.5)

    def test_untracked_metrics_are_none_not_zero(self):
        m = compute_metrics([], [])
        self.assertIsNone(m["median_first_reply_seconds"])
        self.assertIsNone(m["no_show_rate"])
        self.assertIsNone(m["follow_up_conversion"])

    def test_retry_backoff(self):
        self.assertEqual(retry_delays(), [2, 4, 8])


if __name__ == "__main__":
    unittest.main()


class PipelineTest(unittest.TestCase):
    def test_state_derivation_from_recorded_fields(self):
        self.assertEqual(pipeline_state("New"), "NEW")
        self.assertEqual(pipeline_state("New", "Hot"), "QUALIFIED")
        self.assertEqual(pipeline_state("New", "Hot", ack_queued=True), "OWNER_REVIEW")
        self.assertEqual(pipeline_state("New", "Hot", overdue=True), "FOLLOW_UP_DUE")
        self.assertEqual(pipeline_state("Contacted", "Hot"), "CONTACTED")
        self.assertEqual(pipeline_state("Booked", "Hot", overdue=True), "CONVERTED")
        self.assertEqual(pipeline_state("Lost", "Hot"), "LOST")

    def test_transitions(self):
        self.assertTrue(can_transition("NEW", "QUALIFIED"))
        self.assertTrue(can_transition("FOLLOW_UP_DUE", "CONTACTED"))
        self.assertFalse(can_transition("CONVERTED", "FOLLOW_UP_DUE"))
        self.assertFalse(can_transition("NEW", "CONVERTED"))

    def test_empty_contact_refused(self):
        with self.assertRaises(ValueError):
            dedupe_key("t", "  ", "form", NOW)

    def test_double_logged_booking_counts_once(self):
        events = [{"kind": "booked", "lead_id": "1"},
                  {"kind": "booked", "lead_id": "1"},
                  {"kind": "no_show", "lead_id": "1"}]
        m = compute_metrics([], events)
        self.assertEqual((m["bookings"], m["no_show_rate"]), (1, 1.0))
