"""Apply exact source-reviewed date metadata without rewriting source readings."""
from copy import deepcopy
from datetime import date as calendar_date
import json
from pathlib import Path
from publisher_publication import timestamp
from zoneinfo import ZoneInfo

PATH = Path(__file__).resolve().parents[1] / "validation/source-publication-reviews.json"


def publication_date_views(release, relationship, manifest=None):
    if manifest is None:
        manifest = json.loads(PATH.read_text()) if PATH.exists() else {}
    if not manifest:
        return release, relationship
    if manifest.get("schema_version") != "aieo_source_publication_reviews_v1":
        raise ValueError("Unknown publication date review schema")
    release, relationship = deepcopy(release), deepcopy(relationship)
    events = {str(r.get("effective_event_id") or r.get("event_id")): r for r in release.get("evidence", [])}
    readings = {str(r.get("event_id")): r for r in relationship.get("evidence", [])}
    for review in manifest.get("records", []):
        if review.get("release_id") != release.get("release_id"):
            continue
        eid, aid = review["event_id"], review["article_id"]
        if eid not in events or eid not in readings:
            continue
        event, row = events[eid], readings[eid]
        if row.get("reviewed") or event.get("reviewed"):
            continue
        if review.get("review_origin") != "source_reviewed_agent" or review.get("source_reading_complete") is not True:
            raise ValueError("Publication date lacks complete original-source review")
        if {s.get("article_id") for s in event.get("sources", [])} != {aid}:
            raise ValueError("Publication date source membership changed: " + eid)
        if (row.get("evidence_basis_summary", {}).get("source_fingerprints") or {}).get(aid) != review["body_sha256"]:
            raise ValueError("Publication date source bytes changed: " + eid)
        if "publisher_calendar_day" in review:
            if "published_at" in review:
                raise ValueError("Ambiguous publication date precision")
            date = calendar_date.fromisoformat(review["publisher_calendar_day"]).isoformat()
        else:
            parsed = timestamp(review["published_at"])
            if parsed is None:
                raise ValueError("Publication date has no native timezone")
            date = parsed.astimezone(ZoneInfo("Europe/Amsterdam")).date().isoformat()
        title = review.get("translated_headline")
        if title:
            allowed = {review["previous_headline"], title}
            for item in (event, row):
                if item.get("event_title") not in allowed:
                    raise ValueError("Reviewed headline changed: " + eid)
                item["event_title"] = title
        if not release["period_start"] <= date <= release["period_end"]:
            raise ValueError("Publication date moves source outside selected edition")
        replacements = {"published_date": date, "source_language": review["source_language"]}
        for source in [*event.get("sources", []), *row.get("sources", []),
                       *(release.get("units") or {}).get("coverage_articles", [])]:
            if source.get("article_id") != aid:
                continue
            if source.get("url") != review["source_url"] or source.get("published_date") not in {date, review["previous_published_date"]}:
                raise ValueError("Publication date source identity changed: " + eid)
            source.update(replacements)
            if title:
                for field in ("headline", "headline_english"):
                    if field in source:
                        if source[field] not in allowed:
                            raise ValueError("Reviewed headline changed: " + eid)
                        source[field] = title
            if "publisher_calendar_day" in review:
                source.pop("published_at", None)
            elif "published_at" in source:
                source["published_at"] = review["published_at"]
        if review.get("event_date_basis") == "single_source_publication":
            for item in [event, row]:
                if item.get("event_date") not in {date, review["previous_published_date"]}:
                    raise ValueError("Publication date must not replace a distinct event date")
                item["event_date"] = date
    return release, relationship
