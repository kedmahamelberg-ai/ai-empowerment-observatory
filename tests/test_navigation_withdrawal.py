import hashlib
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from source_evidence_quality import assess_body, verified_navigation_only


class NavigationWithdrawal(unittest.TestCase):
    def test_only_intact_directory_can_confirm_an_unavailable_source(self):
        def snapshot(text):
            return dict(body_text=text, text_sha256=hashlib.sha256(text.encode()).hexdigest())

        text = "\n\n".join(["相关链接：", "- 中央部委", "中国政府网"] +
                           ["国务院发展研究中心"] * 42 +
                           ["- 驻外机构", "- 外交新媒体", "- 干部考录"])
        row = snapshot(text)
        self.assertFalse(assess_body(row)["usable_complete_body"])
        self.assertTrue(verified_navigation_only(row))
        self.assertFalse(verified_navigation_only(dict(row, text_sha256="wrong")))
        self.assertFalse(verified_navigation_only(snapshot(text + "\n这是新闻正文。")))
        self.assertFalse(verified_navigation_only(snapshot(text.replace("中国政府网", "报道。中国政府网"))))
        self.assertFalse(verified_navigation_only(snapshot("正文。\n" + text)))
        self.assertFalse(verified_navigation_only(snapshot("")))
