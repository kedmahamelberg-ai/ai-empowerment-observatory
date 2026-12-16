import hashlib
import unittest
from unittest.mock import patch
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import publish_symbiosis_release as publish


class TestAccessHold(unittest.TestCase):
    def setUp(self):
        self.release = {"units": {"coverage_articles": [
            {"article_id": "a", "classification": {"content_basis": "full_text"}}]},
            "evidence": [{"event_id": "e", "member_article_ids": ["a"]}]}
        self.row = {"review_status": "pending", "symbiosis_run_id": "run",
                    "content_basis": "headline_only", "raw_output": {
                        "classification_not_run": True, "reason": "full_article_body_unavailable",
                        "content_basis": "not_available", "input_evidence": {
                            "source_count": 1, "not_available_sources": 1, "full_text_sources": 0,
                            "source_quality": {"a": {"flags": ["no_usable_complete_body"],
                                                     "usable_complete_body": False}}}}}
        self.gate = self.snapshot("Sign in below or create a free account to read 2 free articles")

    def snapshot(self, body):
        return {"article_id": "a", "body_text": body, "text_sha256": hashlib.sha256(body.encode()).hexdigest()}

    def check_rows(self, rows, **kwargs):
        with patch.object(publish, "read_id_rows", return_value=rows):
            publish.require_current_full_text_lineage(self.release, {"a": self.row},
                {"e": kwargs.pop("event", self.row)}, {}, client=object(), **kwargs)

    def test_explicit_matched_hold(self):
        with self.assertRaises(publish.PublishError):
            publish.require_current_full_text_lineage(self.release, {"a": self.row}, {"e": self.row}, {})
        self.check_rows([self.gate])

    def test_unverified_fails_closed(self):
        for rows in ([], [self.gate]*2, [dict(self.gate, text_sha256="wrong")],
                     [self.snapshot("A readable full article. " * 120)], [self.snapshot("short")]):
            with self.assertRaises(publish.PublishError):
                self.check_rows(rows)
        for event in ({}, dict(self.row, symbiosis_run_id="other"), dict(self.row, review_status="accepted"),
                      dict(self.row, raw_output=dict(self.row["raw_output"], classification_not_run=False))):
            with self.assertRaises(publish.PublishError):
                self.check_rows([self.gate], event=event)
        with self.assertRaises(publish.PublishError):
            self.check_rows([self.gate], owner_gold={"e": {}})
        self.release["evidence"][0]["member_article_ids"].append("b")
        with self.assertRaises(publish.PublishError):
            self.check_rows([self.gate])
