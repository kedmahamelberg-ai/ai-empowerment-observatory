from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from publication_source_reviews import publication_source_views, PATH

class PublicationSourceReviewTests(unittest.TestCase):
    def setUp(self):
        self.manifest=json.loads(PATH.read_text())
        self.review=self.manifest["records"][0]
        x=self.review
        self.release={"release_id":self.manifest["release_id"],"evidence":[{"event_id":x["event_id"],"sources":[{"article_id":x["article_id"],"url":x["previous_url"]}]}]}
        self.relationship={"evidence":[{"event_id":x["event_id"],"evidence_basis_summary":{"source_fingerprints":{x["article_id"]:x["previous_body_sha256"]}}}]}
    def test_exact_source_review_changes_only_publication_copy(self):
        before=deepcopy(self.release)
        release,rel=publication_source_views(self.release,self.relationship,self.manifest)
        self.assertEqual(self.release,before)
        self.assertEqual(release["evidence"][0]["sources"][0]["url"],self.review["source_url"])
        self.assertEqual(rel["evidence"][0]["evidence_basis_summary"]["source_fingerprints"][self.review["article_id"]],self.review["body_sha256"])
        self.assertFalse(rel["evidence"][0]["reviewed"])
    def test_changed_bytes_fail_closed(self):
        self.relationship["evidence"][0]["evidence_basis_summary"]["source_fingerprints"][self.review["article_id"]]="0"*64
        with self.assertRaisesRegex(ValueError,"bytes changed"):
            publication_source_views(self.release,self.relationship,self.manifest)
    def test_owner_review_is_never_overwritten(self):
        self.relationship["evidence"][0]["reviewed"]=True
        _,rel=publication_source_views(self.release,self.relationship,self.manifest)
        self.assertEqual(rel,self.relationship)
    def test_changed_source_identity_fails_closed(self):
        self.release["evidence"][0]["sources"][0]["url"]="https://example.com/unrelated"
        with self.assertRaisesRegex(ValueError,"identity changed"):
            publication_source_views(self.release,self.relationship,self.manifest)
