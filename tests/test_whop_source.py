import unittest
from whop_source import SOURCE, extract, run_pipeline, rows_to_csv

GOOD = {"business_name": "Fit Coach Co", "product": "12-Week Program",
        "category": "coaching", "profile_url": "https://whop.com/fit-coach/",
        "website": "https://fitcoach.example.com",
        "public_email": "hello@fitcoach.example.com"}

class WhopSource(unittest.TestCase):
    def test_source_identifier(self):
        rows, _ = run_pipeline([GOOD])
        self.assertEqual(rows[0]["source"], "whop_marketplace")
        self.assertEqual(SOURCE, "whop_marketplace")

    def test_scoring_hot_with_contact(self):
        rows, _ = run_pipeline([GOOD])
        self.assertGreaterEqual(rows[0]["score"], 70)
        self.assertEqual(rows[0]["segment"], "Hot")

    def test_private_data_refused(self):
        bad = dict(GOOD, product="private community members email list export")
        self.assertIsNone(extract(bad))
        rows, skipped = run_pipeline([bad])
        self.assertEqual(rows, []); self.assertEqual(len(skipped), 1)

    def test_non_whop_refused(self):
        self.assertIsNone(extract(dict(GOOD, profile_url="https://example.com/x")))

    def test_dedupe_batch_and_existing(self):
        rows, skipped = run_pipeline([GOOD, dict(GOOD)])
        self.assertEqual(len(rows), 1); self.assertEqual(len(skipped), 1)
        rows2, skipped2 = run_pipeline([GOOD], existing_keys=[rows[0]["dedupe_key"]])
        self.assertEqual(rows2, []); self.assertEqual(len(skipped2), 1)

    def test_no_auto_send_owner_review(self):
        rows, _ = run_pipeline([GOOD])
        self.assertFalse(rows[0]["customer_auto_send"])
        self.assertEqual(rows[0]["pipeline_state"], "OWNER_REVIEW")
        self.assertIn("Fit Coach Co", rows[0]["outreach_draft"])

    def test_missing_contact_unknown_not_invented(self):
        bare = {"business_name": "Bare Seller", "category": "community",
                "profile_url": "https://whop.com/bare-seller/"}
        rows, _ = run_pipeline([bare])
        self.assertEqual(rows[0]["public_email"], "UNKNOWN")
        self.assertEqual(rows[0]["website"], "UNKNOWN")
        self.assertEqual(rows[0]["segment"], "Cold")

    def test_csv_sheet_ready(self):
        rows, _ = run_pipeline([GOOD])
        csv_text = rows_to_csv(rows)
        self.assertIn("whop_marketplace", csv_text)
        self.assertIn("dedupe_key", csv_text.splitlines()[0])

if __name__ == "__main__":
    unittest.main()
