import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from source_evidence_quality import assess_body


class FreeAccountAccessGateTests(unittest.TestCase):
    def test_free_signin_teaser_is_not_a_complete_source(self):
        body = ("A short preview discusses publishing and technology. " * 5
                + "Sign in below or create a free account to read 3 free articles.")
        result = assess_body({"body_text": body, "content_basis": "full_page_extraction",
                              "paywall_detected": False})
        self.assertFalse(result["usable_complete_body"])
        self.assertIn("subscriber_preview_or_access_gate", result["flags"])

    def test_complete_article_discussing_accounts_is_not_a_gate(self):
        body = ("The publisher offers free accounts. An independent researcher explained "
                "its approach to subscriptions and access in detail. " * 12)
        self.assertTrue(assess_body({"body_text": body})["usable_complete_body"])


if __name__ == "__main__":
    unittest.main()
