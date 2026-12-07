"""Apply reviewed original-source identities to publication views; keep collection archives intact."""
from copy import deepcopy
import json
from pathlib import Path
from independent_axes import validate_axes, summarize_axes, signals_from_axes, PATTERNS
from publication_date_reviews import publication_date_views

PATH = Path(__file__).resolve().parents[1] / "validation/source-identity-reviews.json"

def publication_source_views(release, relationship, manifest=None):
    release, relationship = publication_date_views(release, relationship)
    if manifest is None:
        manifest = json.loads(PATH.read_text()) if PATH.exists() else {}
    if manifest.get("release_id") != release.get("release_id"):
        return release, relationship
    if manifest.get("schema_version") != "aieo_source_identity_reviews_v1":
        raise ValueError("Unknown source identity review schema")
    release, relationship = deepcopy(release), deepcopy(relationship)
    events = {str(r.get("effective_event_id") or r.get("event_id")): r for r in release.get("evidence", [])}
    readings = {str(r.get("event_id")): r for r in relationship.get("evidence", [])}
    changed = False
    for review in manifest.get("records", []):
        eid, aid = review["event_id"], review["article_id"]
        if eid not in events or eid not in readings:
            continue
        event, row = events[eid], readings[eid]
        if row.get("reviewed"):
            continue  # An accepted owner decision always has priority.
        if review.get("review_origin") != "source_reviewed_agent" or review.get("source_reading_complete") is not True:
            raise ValueError("Original source has no complete reviewed reading")
        if {s.get("article_id") for s in event.get("sources", [])} != {aid}:
            raise ValueError("Reviewed source membership changed: " + eid)
        source = event["sources"][0]
        if source.get("url") not in {review["previous_url"], review["source_url"]}:
            raise ValueError("Reviewed source identity changed: " + eid)
        basis = row.get("evidence_basis_summary") or {}
        current_hash = (basis.get("source_fingerprints") or {}).get(aid)
        if current_hash not in {review["previous_body_sha256"], review["body_sha256"]}:
            raise ValueError("Reviewed source bytes changed: " + eid)
        validate_axes(review["axes"])
        replacement = {"publisher": review["publisher"], "headline": review["headline"],
                       "url": review["source_url"], "published_date": review["published_date"],
                       "source_language": review["source_language"]}
        source.update(replacement)
        event.update(event_title=review["headline"], event_summary=review["source_note"])
        row["event_title"] = review["headline"]
        row["reasoning"] = review["source_note"]
        for article in (release.get("units") or {}).get("coverage_articles", []):
            if article.get("article_id") == aid:
                article.update(replacement, headline_original=review["headline"], headline_english=review["headline"])
        row.update(axes=deepcopy(review["axes"]), content_basis="full_text", evidence_status="sufficient",
                   source_note=review["source_note"], reviewed=False, review_status="source_audit_correction")
        for item in row.get("sources", []):
            if item.get("article_id") == aid:
                item.update(replacement)
        row["evidence_basis_summary"] = {**basis, "source_count": 1, "full_text_sources": 1,
            "body_coverage": "complete_written_source", "source_fingerprints": {aid: review["body_sha256"]},
            "source_quality": {aid: {"quality_version": "source_identity_review_v1",
                "usable_complete_body": True, "flags": [], "body_sha256": review["body_sha256"],
                "characters": review["characters"], "source_language": review["source_language"],
                "scope": "written_page", "automated_check_is_not_completeness_certification": True}}}
        row["public_takeaway"] = review["source_note"]
        row["evidence_summary"] = review["source_note"]
        row["public_signals"] = signals_from_axes(row["axes"], distribution=row.get("distribution_signal", "not_shown"))
        row["relationship_patterns"] = {key: False for key in PATTERNS}
        row["relationship_evidence"] = {}
        row["relationship_pattern_status"] = "assessed"
        changed = True
        row["correction_provenance"] = {"review_origin": review["review_origin"],
            "previous_url": review["previous_url"], "body_sha256": review["body_sha256"]}
    if changed:
        relationship["directional_summary"] = summarize_axes(relationship["evidence"])
    return release, relationship
