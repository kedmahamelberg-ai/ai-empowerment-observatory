from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from publisher_publication import BASIS, native_publication, publication_timestamp, store_publication
from publication_date_reviews import publication_date_views, PATH
from release_common import date_for_article

URL = "https://example.com/news/source"
NOW = datetime(2026, 12, 7, tzinfo=timezone.utc)
HTML = '<link rel="canonical" href="' + URL + '"><meta property="article:published_time" content="2026-12-04T12:53:01.046Z">'


class PublisherPublicationTests(unittest.TestCase):
    def native(self, html=HTML):
        return native_publication(html, URL, now=NOW)

    def test_native_publication_replaces_search_date_in_amsterdam_release(self):
        row = {"canonical_url": URL, "published_at": "2026-12-06T00:39:03Z", "source_metadata": {
            "publisher_publication": {**self.native(), "body_sha256": "a" * 64}}}
        self.assertEqual(date_for_article(row).isoformat(), "2026-12-04")
        self.assertEqual(row["published_at"], "2026-12-06T00:39:03Z")

    def test_modification_alone_is_not_publication(self):
        self.assertEqual(self.native(HTML.replace("article:published_time", "article:modified_time")), {})

    def test_other_article_canonical_is_not_evidence(self):
        self.assertEqual(self.native(HTML.replace('href="' + URL, 'href="https://example.com/other')), {})

    def test_conflicting_native_dates_are_held(self):
        self.assertEqual(self.native(HTML + '<meta property="article:published_time" content="2026-12-05T00:00:00Z">'), {})

    def test_missing_timezone_and_future_date_are_held(self):
        for value in ["2026-12-04", "2026-12-04T12:00:00", "2027-01-01T00:00:00Z"]:
            self.assertEqual(self.native(HTML.replace("2026-12-04T12:53:01.046Z", value)), {})

    def test_jsonld_requires_exact_article_identity(self):
        base = '<link rel="canonical" href="' + URL + '">'
        for identity in ["https://example.com/other", None]:
            data = {"@type": "NewsArticle", "datePublished": "2026-12-04T12:53:01.046Z", "url": identity}
            self.assertEqual(self.native(base + '<script type="application/ld+json">' + json.dumps(data) + '</script>'), {})
        data["url"] = URL
        value = self.native(base + '<script type="application/ld+json">' + json.dumps(data) + '</script>')["published_at"]
        self.assertEqual(datetime.fromisoformat(value.replace("Z", "+00:00")), datetime(2026, 12, 4, 12, 53, 1, 46000, tzinfo=timezone.utc))

    def test_missing_body_proof_or_changed_identity_cannot_override_feed(self):
        row = {"canonical_url": URL, "published_at": "2026-12-06T00:00:00Z", "source_metadata": {"publisher_publication": self.native()}}
        self.assertEqual(publication_timestamp(row), row["published_at"])
        row["source_metadata"]["publisher_publication"].update(body_sha256="a" * 64, canonical_url="https://example.com/other")
        self.assertEqual(publication_timestamp(row), row["published_at"])

    def test_explicit_source_review_has_priority(self):
        row = {"canonical_url": URL, "published_at": "2026-12-06T00:00:00Z", "source_metadata": {
            "source_review": {"publication_date_status": "verified"},
            "publisher_publication": {**self.native(), "body_sha256": "a" * 64}}}
        self.assertEqual(publication_timestamp(row), row["published_at"])
        row["source_metadata"]["source_review"]["publication_date_status"] = "unverified"
        self.assertIsNone(date_for_article(row))

    def test_persistence_preserves_other_metadata_and_search_timestamp(self):
        rows = [{"article_id": "a", "canonical_url": URL, "source_metadata": {"thumbnail": "keep", "note": "keep"}}]
        class Client:
            def __init__(self): self.patch = None
            def table(self, name): return self
            def select(self, fields): return self
            def eq(self, *args): return self
            def limit(self, n): return self
            def update(self, patch): self.patch = patch; return self
            def execute(self): return SimpleNamespace(data=rows)
        client = Client()
        store_publication(client, "a", URL, {"publisher_publication": self.native()}, {"body_sha256": "a" * 64})
        self.assertEqual(set(client.patch), {"source_metadata"})
        self.assertEqual(client.patch["source_metadata"]["thumbnail"], "keep")
        self.assertEqual(client.patch["source_metadata"]["note"], "keep")
        rows[0]["source_metadata"]["source_review"] = {"publication_date_status": "verified"}
        client.patch = None
        store_publication(client, "a", URL, {"publisher_publication": self.native()}, {"body_sha256": "a" * 64})
        self.assertIsNone(client.patch)


class ReviewedPublicationDateTests(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads(PATH.read_text())
        r = self.manifest["records"][0]
        self.r = r
        source = {"article_id": r["article_id"], "url": r["source_url"], "published_date": r["previous_published_date"], "source_language": "un"}
        self.release = {"release_id": r["release_id"], "period_start": "2026-11-30", "period_end": "2026-12-06", "evidence": [
            {"event_id": r["event_id"], "event_date": "2026-12-06", "sources": [deepcopy(source)], "event_summary": "keep"}],
            "units": {"coverage_articles": [deepcopy(source)]}}
        self.relationship = {"evidence": [{"event_id": r["event_id"], "event_date": "2026-12-06", "axes": {"preserve": True},
            "sources": [deepcopy(source)], "evidence_basis_summary": {"source_fingerprints": {r["article_id"]: r["body_sha256"]}}}]}

    def test_exact_review_changes_only_date_and_verified_language(self):
        before = deepcopy(self.release)
        release, rel = publication_date_views(self.release, self.relationship, self.manifest)
        self.assertEqual(self.release, before)
        self.assertEqual(release["evidence"][0]["event_date"], "2026-12-04")
        self.assertEqual(rel["evidence"][0]["event_date"], "2026-12-04")
        self.assertEqual(rel["evidence"][0]["axes"], {"preserve": True})
        self.assertEqual(release["evidence"][0]["event_summary"], "keep")
        self.assertEqual(release["units"]["coverage_articles"][0]["source_language"], "en")
        self.assertEqual(publication_date_views(release, rel, self.manifest), (release, rel))

    def test_changed_body_identity_and_membership_fail_closed(self):
        for change in ["body", "identity", "membership"]:
            release, rel = deepcopy(self.release), deepcopy(self.relationship)
            if change == "body": rel["evidence"][0]["evidence_basis_summary"]["source_fingerprints"][self.r["article_id"]] = "0" * 64
            elif change == "identity": release["evidence"][0]["sources"][0]["url"] = "https://example.com/wrong"
            else: release["evidence"][0]["sources"].append({"article_id": "other"})
            with self.assertRaises(ValueError): publication_date_views(release, rel, self.manifest)

    def test_owner_review_remains_unchanged(self):
        self.relationship["evidence"][0]["reviewed"] = True
        self.assertEqual(publication_date_views(self.release, self.relationship, self.manifest), (self.release, self.relationship))

    def test_out_of_edition_and_distinct_event_dates_are_not_rewritten(self):
        for value in ["2026-11-28", "2026-12-02"]:
            release = deepcopy(self.release)
            if value == "2026-11-28": release["period_start"] = "2026-12-05"
            else: release["evidence"][0]["event_date"] = value
            with self.assertRaises(ValueError): publication_date_views(release, self.relationship, self.manifest)

    def test_another_edition_remains_unchanged(self):
        self.release["release_id"] = "2026-W48"
        self.assertEqual(publication_date_views(self.release, self.relationship, self.manifest), (self.release, self.relationship))


if __name__ == "__main__": unittest.main()
