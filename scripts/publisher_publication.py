"""Read explicit publication dates from the exact complete publisher page."""
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
import json
import re
from urllib.parse import urljoin, urlsplit, urlunsplit

BASIS = "publisher_native_publication_v1"


def identity(url):
    parts = urlsplit(str(url or ""))
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        return ""
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), parts.query, ""))


def timestamp(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None
    # A date-only or timezone-free value must not silently become UTC midnight.
    if parsed.tzinfo is None or parsed.year < 1990:
        return None
    return parsed.astimezone(timezone.utc)


class PublicationHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.canonicals, self.dates, self.jsonld = [], [], []
        self.script = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "link" and a.get("href") and "canonical" in (a.get("rel") or "").lower().split():
            self.canonicals.append(a["href"])
        if tag == "meta" and (a.get("property") or a.get("name") or "").lower() == "article:published_time":
            self.dates.append(a.get("content"))
        if tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
            self.script = []

    def handle_data(self, data):
        if self.script is not None:
            self.script.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.script is not None:
            try:
                self.jsonld.append(json.loads("".join(self.script)))
            except (ValueError, TypeError):
                pass
            self.script = None


def native_publication(html, source_url, *, now=None):
    parser = PublicationHTML()
    parser.feed(html)
    canonical = {identity(urljoin(source_url, url)) for url in parser.canonicals}
    if canonical != {identity(source_url)} or not identity(source_url):
        return {}  # No guessing across different articles, mirrors or listing pages.
    values = list(parser.dates)

    def article_dates(node, depth=0):
        if depth > 10:
            return
        if isinstance(node, list):
            for entry in node:
                article_dates(entry, depth + 1)
        elif isinstance(node, dict):
            types = node.get("@type", [])
            types = types if isinstance(types, list) else [types]
            if {value for value in types if isinstance(value, str)} & {"Article", "NewsArticle", "BlogPosting"}:
                url = node.get("url") or node.get("mainEntityOfPage") or node.get("@id")
                if isinstance(url, dict):
                    url = url.get("@id")
                if url and identity(urljoin(source_url, str(url))) == identity(source_url) and node.get("datePublished"):
                    values.append(node["datePublished"])
            article_dates(node.get("@graph", []), depth + 1)

    for node in parser.jsonld:
        article_dates(node)
    parsed = [timestamp(value) for value in values]
    if not parsed or any(value is None for value in parsed) or len(set(parsed)) != 1:
        return {}
    date = parsed[0]
    if date > (now or datetime.now(timezone.utc)) + timedelta(days=1):
        return {}
    return {"basis": BASIS, "canonical_url": source_url,
            "published_at": date.isoformat().replace("+00:00", "Z")}


def publication_timestamp(row):
    metadata = row.get("source_metadata") or {}
    reviewed = metadata.get("source_review") or {}
    native = metadata.get("publisher_publication") or {}
    if (not reviewed.get("publication_date_status")
            and native.get("basis") == BASIS
            and identity(native.get("canonical_url")) == identity(row.get("canonical_url"))
            and re.fullmatch(r"[0-9a-f]{64}", str(native.get("body_sha256") or ""))
            and timestamp(native.get("published_at"))):
        return native["published_at"]
    return row.get("published_at")


def store_publication(client, article_id, url, result, quality):
    native = result.get("publisher_publication") or {}
    if native.get("basis") != BASIS or identity(native.get("canonical_url")) != identity(url):
        return
    rows = (client.table("articles").select("article_id,canonical_url,source_metadata")
            .eq("article_id", article_id).limit(1).execute().data or [])
    if len(rows) != 1 or identity(rows[0].get("canonical_url")) != identity(url):
        return
    metadata = dict(rows[0].get("source_metadata") or {})
    if (metadata.get("source_review") or {}).get("publication_date_status"):
        return  # Keep explicit verified/unverified source-review decisions.
    native = {**native, "body_sha256": quality["body_sha256"]}
    if metadata.get("publisher_publication") == native:
        return
    metadata["publisher_publication"] = native
    (client.table("articles").update({"source_metadata": metadata})
     .eq("article_id", article_id).eq("canonical_url", rows[0]["canonical_url"]).execute())
