from pathlib import Path
import json
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from publication_date_reviews import publication_date_views


class CalendarDay(unittest.TestCase):
    def test_calendar_date_and_translated_identity(self):
        manifest = json.loads((ROOT / 'validation/source-publication-reviews.json').read_text())
        r = next(x for x in manifest["records"] if x.get("publisher_calendar_day") == "2026-12-26")
        aid = r["article_id"]
        article = dict(article_id=aid, url=r["source_url"], published_date="2026-12-27",
                       headline_english=r["previous_headline"], headline_original="兰德报告")
        event = dict(event_id=r["event_id"], event_title=r["previous_headline"],
                     event_date="2026-12-27", sources=[article])
        release = dict(release_id=r["release_id"], period_start="2026-12-21",
                       period_end="2026-12-27", evidence=[event], units=dict(coverage_articles=[article]))
        row = dict(event, evidence_basis_summary=dict(source_fingerprints={aid:r["body_sha256"]}))
        result, readings = publication_date_views(release, dict(evidence=[row]), manifest)
        source = result["units"]["coverage_articles"][0]
        self.assertEqual(source["published_date"], "2026-12-26")
        self.assertNotIn("published_at", source)
        self.assertEqual(source["headline_original"], "兰德报告")
        self.assertIn("RAND", readings["evidence"][0]["event_title"])
        self.assertEqual(publication_date_views(result, readings, manifest), (result, readings))
        row["event_title"] = "Changed by editor"
        with self.assertRaises(ValueError):
            publication_date_views(release, dict(evidence=[row]), manifest)
