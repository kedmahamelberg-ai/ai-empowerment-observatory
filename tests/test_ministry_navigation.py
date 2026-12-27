import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from source_evidence_quality import assess_body


class MinistryFooter(unittest.TestCase):
    def test_directory_is_not_reporting(self):
        menu = '相关链接：\n\n- 中央部委\n中国政府网\n' + '教育部\n' * 40 + '重要链接\n- 干部考录'
        self.assertIn('ministry_navigation_only', assess_body({'body_text': menu})['flags'])
        actual = 'The council appointed its first secretary-general by consensus, according to the spokesman. ' * 4
        self.assertTrue(assess_body({'body_text': actual + menu})['usable_complete_body'])
