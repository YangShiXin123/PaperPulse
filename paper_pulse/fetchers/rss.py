from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qs, urlparse

from ..journal_metrics import normalize_issn
from ..models import (
    Paper,
    SOURCE_RSS,
    clean_whitespace,
    make_paper_id,
    normalize_doi,
)
from .base import BaseFetcher, build_http_client

_TAG_RE = re.compile(r"<[^>]+>")
_DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s\"'<>)\]]+)", re.IGNORECASE)
_RSS_TITLE_SUFFIX_RE = re.compile(
    r"\s*[-:|–—]\s*(latest articles?|recent articles?|current issue|table of contents|"
    r"new\s+toc|toc|new articles?|rss feed|online first|early access|latest results|articles?)\s*$",
    re.IGNORECASE,
)
_VENUE_NOISE_RE = re.compile(
    r"(,\s*published\s+online\b.*|;\s*doi:.*|\bdoi:\s*10\.\d+.*|\s*\(issn[^)]*\))$",
    re.IGNORECASE,
)


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1].lower()
    return tag.lower()


def _strip_html(text: str | None) -> str:
    if not text:
        return ""
    unescaped = html.unescape(text)
    cleaned = _TAG_RE.sub(" ", unescaped)
    return clean_whitespace(cleaned)


def _parse_feed_date(raw: str | None) -> str:
    val = clean_whitespace(raw)
    if not val:
        return ""
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", val)
    if m:
        return m.group(1)
    m_ym = re.match(r"^(\d{4})-(\d{2})$", val)
    if m_ym:
        return f"{m_ym.group(1)}-{m_ym.group(2)}-01"
    try:
        dt = parsedate_to_datetime(val)
        return dt.strftime("%Y-%m-%d")
    except Exception:  # noqa: BLE001
        pass
    m_y = re.search(r"\b(19\d{2}|20\d{2})\b", val)
    return f"{m_y.group(1)}-01-01" if m_y else ""


def _clean_venue(raw_title: str, feed_url: str = "") -> str:
    v = _strip_html(raw_title)
    v = _VENUE_NOISE_RE.sub("", v).strip(" ,;:-–—")
    v = _RSS_TITLE_SUFFIX_RE.sub("", v).strip(" -:|–—")
    # Springer search RSS uses generic "Latest Results" but includes channel-name=... in URL
    if v.lower() in ("", "latest results", "search results", "rss", "feed") and feed_url:
        qs = parse_qs(urlparse(feed_url).query)
        cname = (qs.get("channel-name") or [""])[0]
        if cname:
            v = clean_whitespace(cname)
    return v


def _extract_doi_from_text(*candidates: str) -> str:
    for text in candidates:
        if not text:
            continue
        m = _DOI_RE.search(text)
        if m:
            return normalize_doi(m.group(1).rstrip(".,;"))
    return ""


def _parse_item_element(
    item: ET.Element,
    *,
    channel_venue: str,
    channel_issn: str,
    topic_id: str | None,
) -> Paper | None:
    title = ""
    link = ""
    pdf_url = ""
    abstract = ""
    content_fallback = ""
    pub_date = ""
    doi = ""
    venue = ""
    issns: list[str] = []
    authors: list[str] = []
    guid_text = ""

    # RDF about attribute often holds the article URL
    for attr_k, attr_v in item.attrib.items():
        if _local_name(attr_k) == "about" and attr_v and not link:
            link = attr_v.strip()

    for child in item:
        lname = _local_name(child.tag)
        text = clean_whitespace("".join(child.itertext()))

        if lname == "title" and not title:
            title = _strip_html(text)
        elif lname == "link":
            href = (child.attrib.get("href") or "").strip()
            rel = (child.attrib.get("rel") or "").lower()
            ctype = (child.attrib.get("type") or "").lower()
            candidate = href or text
            if candidate:
                if "pdf" in ctype or candidate.lower().endswith(".pdf"):
                    pdf_url = candidate
                elif not link or rel == "alternate":
                    link = candidate
        elif lname == "enclosure":
            href = (child.attrib.get("url") or "").strip()
            ctype = (child.attrib.get("type") or "").lower()
            if href and ("pdf" in ctype or href.lower().endswith(".pdf")):
                pdf_url = href
        elif lname == "guid":
            guid_text = text
        elif lname in ("description", "summary") and not abstract:
            abstract = _strip_html(text)
        elif lname in ("encoded", "content") and not content_fallback:
            content_fallback = _strip_html(text)
        elif lname in ("publicationdate", "date", "pubdate", "published", "updated"):
            if not pub_date:
                pub_date = _parse_feed_date(text)
        elif lname == "doi" and not doi:
            doi = normalize_doi(text)
        elif lname == "identifier" and not doi:
            if "10." in text or "doi" in text.lower():
                doi = _extract_doi_from_text(text) or normalize_doi(text)
        elif lname in ("publicationname", "source") and not venue:
            venue = _strip_html(text)
        elif lname in ("issn", "eissn"):
            norm = normalize_issn(text)
            if norm and norm not in issns:
                issns.append(norm)
        elif lname in ("creator", "author"):
            name_el = None
            for sub in child:
                if _local_name(sub.tag) == "name":
                    name_el = sub
                    break
            au = clean_whitespace("".join(name_el.itertext())) if name_el is not None else text
            if au and au not in authors:
                authors.append(au)

    if not title:
        return None
    if not abstract and content_fallback:
        abstract = content_fallback
    if not doi:
        doi = _extract_doi_from_text(link, guid_text, abstract)
    if not link and guid_text.startswith("http"):
        link = guid_text
    if not link and doi:
        link = f"https://doi.org/{doi}"
    if channel_issn:
        c_norm = normalize_issn(channel_issn)
        if c_norm and c_norm not in issns:
            issns.append(c_norm)

    final_venue = _clean_venue(venue) or channel_venue or "RSS"

    return Paper(
        paper_id=make_paper_id(
            doi=doi,
            title=title,
            fallback_source=SOURCE_RSS,
        ),
        title=title,
        authors=authors,
        abstract=abstract,
        published_date=pub_date,
        source=SOURCE_RSS,
        sources=[SOURCE_RSS],
        url=link,
        pdf_url=pdf_url,
        doi=doi,
        venue=final_venue,
        issn=",".join(issns),
        topic_ids=[topic_id] if topic_id else [],
    )


def parse_rss_feed(
    xml_text: str,
    *,
    feed_url: str = "",
    topic_id: str | None = None,
    max_results: int = 20,
) -> list[Paper]:
    stripped = xml_text.lstrip("\ufeff \t\r\n")
    head_low = stripped[:200].lower()
    if head_low.startswith(("<!doctype html", "<html")) or "<title>radware captcha" in head_low:
        raise ValueError("该 RSS 站点返回了网页/人机验证页（非 XML），建议改用 Crossref 期刊 ISSN 追更")
    root = ET.fromstring(stripped)
    root_name = _local_name(root.tag)

    channel_title = ""
    channel_issn = ""
    items: list[ET.Element] = []

    if root_name == "feed":
        # Atom 1.0
        for child in root:
            lname = _local_name(child.tag)
            if lname == "title" and not channel_title:
                channel_title = clean_whitespace("".join(child.itertext()))
            elif lname == "entry":
                items.append(child)
    elif root_name == "rdf":
        # RSS 1.0 / RDF (Nature, Springer PRISM, ScienceDirect)
        for child in root:
            lname = _local_name(child.tag)
            if lname == "channel":
                for sub in child:
                    sl = _local_name(sub.tag)
                    if sl == "title" and not channel_title:
                        channel_title = clean_whitespace("".join(sub.itertext()))
                    elif sl in ("issn", "eissn") and not channel_issn:
                        channel_issn = clean_whitespace("".join(sub.itertext()))
            elif lname == "item":
                items.append(child)
    else:
        # Standard RSS 2.0
        channel = None
        for child in root:
            if _local_name(child.tag) == "channel":
                channel = child
                break
        container = channel if channel is not None else root
        for child in container:
            lname = _local_name(child.tag)
            if lname == "title" and not channel_title:
                channel_title = clean_whitespace("".join(child.itertext()))
            elif lname in ("issn", "eissn") and not channel_issn:
                channel_issn = clean_whitespace("".join(child.itertext()))
            elif lname == "item":
                items.append(child)

    channel_venue = _clean_venue(channel_title, feed_url=feed_url)
    papers: list[Paper] = []
    limit = max(1, int(max_results))
    for elem in items[:limit]:
        paper = _parse_item_element(
            elem,
            channel_venue=channel_venue,
            channel_issn=channel_issn,
            topic_id=topic_id,
        )
        if paper is not None:
            papers.append(paper)
    return papers


class RssFetcher(BaseFetcher):
    source_name = SOURCE_RSS

    def fetch(
        self,
        query: str = "",
        *,
        max_results: int = 15,
        lookback_days: int = 180,
        topic_id: str | None = None,
        rss_urls: list[str] | None = None,
    ) -> list[Paper]:
        urls = [u.strip() for u in (rss_urls or []) if u and u.strip().startswith(("http://", "https://"))]
        if not urls and query.strip().startswith(("http://", "https://")):
            urls = [query.strip()]
        if not urls:
            return []

        per_feed = max(3, int(max_results))
        collected: list[Paper] = []
        with build_http_client(timeout=20.0) as client:
            for url in urls:
                resp = client.get(
                    url,
                    headers={
                        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml;q=0.9, */*;q=0.8"
                    },
                )
                resp.raise_for_status()
                collected.extend(
                    parse_rss_feed(
                        resp.text,
                        feed_url=url,
                        topic_id=topic_id,
                        max_results=per_feed,
                    )
                )
        return collected
