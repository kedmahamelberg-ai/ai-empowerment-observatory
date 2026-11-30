import sys
import os
import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from source_evidence_quality import assess_body

DIGEST = ('The story in brief\nA short second-hand account of another publication. '
          'What this means for your career\nTraining advice and course promotion. '
          'Original reporting:\nAn external publisher.')


class SyndicatedScope(unittest.TestCase):
    def test_saved_digest_is_not_complete_source_evidence(self):
        for text in (DIGEST, DIGEST.upper().replace(' ', '\n')):
            result = assess_body({'body_text': text, 'content_basis': 'full_page_extraction'})
            self.assertFalse(result['usable_complete_body'])
            self.assertIn('syndicated_summary_only', result['flags'])

    def test_original_reporting_label_alone_does_not_reject_an_article(self):
        text = 'Original reporting: a detailed account of a public meeting and the proposals discussed by its participants. ' * 3
        self.assertTrue(assess_body({'body_text': text, 'content_basis': 'full_source'})['usable_complete_body'])

    def test_expired_event_listing_is_not_current_reporting(self):
        listing='Cet évènement est passé ! Rencontre citoyenne sur l’intelligence artificielle. ' * 3
        result=assess_body({'body_text':listing,'content_basis':'full_source'})
        self.assertIn('past_event_listing_not_reporting',result['flags'])

    def test_chinese_read_more_teaser_is_not_full_article(self):
        teaser='View Larger Image\n联合国大学澳门人工智能大会探讨教育。\n阅读全文\nDpi Web-Chinese'
        result=assess_body({'body_text':teaser,'content_basis':'full_source'})
        self.assertIn('article_teaser_only',result['flags'])

    def test_html_scope_is_checked_before_extraction_can_strip_scope_labels(self):
        missing = [name for name in ('bs4', 'trafilatura', 'tldextract', 'pypdf')
                   if importlib.util.find_spec(name) is None]
        if missing:
            if os.environ.get('AIEO_REQUIRE_EXTRACTION_TESTS') == '1':
                raise RuntimeError('Missing required extraction dependencies: ' + ', '.join(missing))
            self.skipTest('HTML acquisition test needs requirements-extraction.txt')
        import brief_backfill_article_content as acquisition
        html = '<title>Publisher digest</title><article>' + DIGEST + '</article>'
        with patch.object(acquisition, 'choose_best_extraction') as extract:
            result = acquisition.extract_html_result(html, {'final_url': 'https://example.org/digest'})
        self.assertEqual(result['outcome'], 'syndicated_summary_only')
        extract.assert_not_called()
        self.assertNotIn('body_text', result)
