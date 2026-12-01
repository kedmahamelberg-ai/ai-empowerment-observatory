import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from complete_content import source_check
from release_common import date_for_article

class SourcePublicationHoldTests(unittest.TestCase):
    def test_digest_cannot_qualify_even_with_old_full_body_flag(self):
        basis = {"source_quality": {"a": {"usable_complete_body": True, "flags": [], "body_sha256": "a"*64}}, "source_fingerprints": {"a": "a"*64}}
        result = source_check({"article_id": "a", "url": "https://www.lsbr.uk/news/503b-fda-inspection-surge-driven-by-artificial-intelligence"}, basis)
        self.assertFalse(result["eligible"])
        self.assertIn("syndicated_digest_not_original", result["reason_codes"])

    def test_unverified_original_date_does_not_fall_back_to_discovery(self):
        self.assertIsNone(date_for_article({"published_at": "2026-11-29", "first_seen_at": "2026-11-30", "source_metadata": {"source_review": {"publication_date_status": "unverified"}}}))

    def test_valid_dated_original_keeps_its_date(self):
        self.assertEqual(str(date_for_article({"published_at": "2026-11-28"})), "2026-11-28")

    def test_remaining_frozen_digests_cannot_qualify(self):
        basis = {"source_quality": {"a": {"usable_complete_body": True, "flags": [], "body_sha256": "a"*64}}, "source_fingerprints": {"a": "a"*64}}
        for path in ("retail-artificial-intelligence-worker-protections", "nh-s-business-artificial-intelligence-changing-the-way-new-hampshire-businesses-operate-2", "opinion-finding-hope-in-artificial-intelligence", "how-artificial-intelligence-is-reshaping-university-assessment", "review-finds-artificial-intelligence-surpasses-ninety-percent-accuracy-in-microstructure-analysis"):
            with self.subTest(path=path):
                result = source_check({"article_id": "a", "url": "https://www.lsbr.uk/news/"+path}, basis)
                self.assertIn("syndicated_digest_not_original", result["reason_codes"])
