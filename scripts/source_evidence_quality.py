"""Check saved source bytes before using them as complete article evidence."""
from __future__ import annotations

import hashlib
import re
from typing import Any

QUALITY_VERSION = "stored_source_quality_v4"
ACCESS_GATES = (
    r"you have\s+\d+(?:[.,]\d+)?\s*%\s+of (?:this|the) article",
    r"(?:remaining|reste)\s+\d+(?:[.,]\d+)?\s*%",
    r"(?:subscribe|sign in|log in) to (?:continue reading|read (?:the full|this) article)",
    r"(?:cet article|la suite de cet article) est r[eé]serv[eé](?:e)? aux abonn[eé]s",
    r"already (?:a subscriber|subscribed)\??\s*(?:sign|log) in",
    r"sign in\s+below\s+or\s+create\s+a\s+free\s+account\s+to\s+read\s+\d+\s+free\s+articles?",
    r"enable javascript and cookies to continue",
    r"checking (?:your browser|if the site connection is secure)",
)


def syndicated_summary_only(body: str) -> bool:
    """A career-advice digest is not the original report it links to."""
    normalized = re.sub(r"\s+", " ", str(body)).casefold()
    return all(marker in normalized for marker in (
        "the story in brief", "what this means for your career", "original reporting"))


def assess_body(row: dict[str, Any], *, language: str = "") -> dict[str, Any]:
    body = str(row.get("body_text") or "").strip()
    flags = []
    actual_hash = hashlib.sha256(str(row.get("body_text") or "").encode("utf-8")).hexdigest()
    if not body:
        flags.append("body_missing")
    # A video-only ministry page can yield a long link directory.
    if (re.match(r'^相关链接[：:]\s*[-•]?\s*中央部委', body)
            and '中国政府网' in body and '干部考录' in body):
        flags.append("ministry_navigation_only")
    if syndicated_summary_only(body):
        flags.append("syndicated_summary_only")
    if re.search(r"cet [eé]v[eéè]nement est pass[eé]", body, re.I):
        flags.append("past_event_listing_not_reporting")
    if len(body) < 1000 and '阅读全文' in body and ('View Larger Image' in body or 'Dpi Web-Chinese' in body):
        flags.append("article_teaser_only")
    if body and row.get("text_sha256") and actual_hash != row["text_sha256"]:
        flags.append("body_hash_mismatch")
    if row.get("paywall_detected") is True or str(row.get("paywall_detected")).lower() == "true":
        flags.append("access_gate_recorded")
    if any(re.search(pattern, body, re.I) for pattern in ACCESS_GATES):
        flags.append("subscriber_preview_or_access_gate")
    replacement = body.count("\ufffd")
    mojibake = len(re.findall(r"[ÃÂ][\u0080-\u00bf]|[äåæçèé][\u0080-\u00bf\u2000-\u20ff]{2}", body))
    cjk = len(re.findall(r"[\u3400-\u9fff]", body))
    if replacement > max(4, len(body) * .005) or (len(body) > 200 and mojibake > max(5, len(body) * .025) and cjk < 8):
        flags.append("corrupted_encoding")
    if body and sum(char.isalpha() for char in body) < 80:
        flags.append("too_little_written_content")
    basis = str(row.get("content_basis") or "")
    if basis in {"headline_only", "headline_and_snippet", "article_summary", "abstract_only", "discovery_snippet"}:
        flags.append("partial_source")
    return {"quality_version": QUALITY_VERSION, "usable_complete_body": not flags,
            "flags": flags, "body_sha256": actual_hash if body else None,
            "characters": len(body), "source_language": language,
            "scope": "written_page", "automated_check_is_not_completeness_certification": True}


def evidence_chunks(text: str, *, limit: int = 6000, overlap: int = 240) -> list[dict[str, Any]]:
    """Cover every character; boundaries and hashes make omissions testable."""
    if limit <= overlap or overlap < 0:
        raise ValueError("Invalid evidence chunk size")
    result = []
    start = 0
    while start < len(text):
        end = min(start + limit, len(text))
        if end < len(text):
            boundary = text.rfind("\n", start + limit // 2, end)
            if boundary > start:
                end = boundary + 1
        part = text[start:end]
        result.append({"start": start, "end": end, "text": part,
                       "sha256": hashlib.sha256(part.encode("utf-8")).hexdigest()})
        if end == len(text):
            break
        start = end - overlap
    return result


def verified_access_gate(row: dict[str, Any]) -> bool:
    """Require intact saved bytes and positive access-gate evidence."""
    result = assess_body(row)
    return bool(result["body_sha256"] and result["body_sha256"] == row.get("text_sha256")
                and {"access_gate_recorded", "subscriber_preview_or_access_gate"}.intersection(result["flags"]))



def verified_navigation_only(row: dict[str, Any]) -> bool:
    """Confirm an intact directory snapshot, never an abbreviated article."""
    result = assess_body(row)
    if (result["flags"] != ["ministry_navigation_only"]
            or result["body_sha256"] != row.get("text_sha256")):
        return False
    lines = [line.strip() for line in row["body_text"].splitlines() if line.strip()]
    return (len(lines) >= 40 and lines[0] in {"相关链接：", "相关链接:"}
            and lines[-1] == "- 干部考录"
            and "- 驻外机构" in lines and "- 外交新媒体" in lines
            and all(re.fullmatch(r"(?:- )?[\u3400-\u9fff—：:]{1,32}", line)
                    for line in lines))
