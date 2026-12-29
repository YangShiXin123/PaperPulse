from __future__ import annotations

import html
import re
from typing import Any

from ..journal_metrics import normalize_issn
from ..models import (
    Paper,
    SOURCE_CROSSREF,
    clean_whitespace,
    make_paper_id,
    normalize_doi,
)
from .base import BaseFetcher, build_http_client, lookback_start_date, today_iso

CROSSREF_WORKS_URL = "https://api.crossref.org/works"
CROSSREF_JOURNAL_URL = "https://api.crossref.org/journals/{issn}/works"

_TAG_RE = re.compile(r"<[^>]+>")


def _strip_tags(text: str | None) -> str:
    if not text:
        return ""
    unescaped = html.unescape(text)
    return clean_whitespace(_TAG_RE.sub(" ", unescaped))


def _extract_date(item: dict[str, Any]) -> str:
    for key in ("published-online", "published-print", "published", "issued", "created"):
        block = item.get(key)
        if not isinstance(block, dict):
            continue
        parts_list = block.get("date-parts")
        if not parts_list or not isinstance(parts_list, list):
            continue
        parts = parts_list[0]
        if not parts or not isinstance(parts, list) or not parts[0]:
            continue
        try:
            year = int(parts[0])
            month = int(parts[1]) if len(parts) >= 2 and parts[1] else 1
            day = int(parts[2]) if len(parts) >= 3 and parts[2] else 1
            return f"{year:04d}-{max(1, min(12, month)):02d}-{max(1, min(31, day)):02d}"
        except (TypeError, ValueError):
            continue
    return ""


def parse_crossref_items(
    items: list[dict[str, Any]],
    *,
    topic_id: str | None = None,
    fallback_issn: str = "",
) -> list[Paper]:
    papers: list[Paper] = []

    for item in items:
        raw_titles = item.get("title") or []
        title = _strip_tags(raw_titles[0] if isinstance(raw_titles, list) and raw_titles else str(raw_titles or ""))
        if not title:
            continue

        doi = normalize_doi(str(item.get("DOI") or ""))
        abstract = _strip_tags(str(item.get("abstract") or ""))

        authors: list[str] = []
        for au in item.get("author") or []:
            if not isinstance(au, dict):
                continue
            name = clean_whitespace(str(au.get("name") or ""))
            if not name:
                given = clean_whitespace(str(au.get("given") or ""))
                family = clean_whitespace(str(au.get("family") or ""))
                name = f"{given} {family}".strip() if given else family
            if name:
                authors.append(name)

        containers = item.get("container-title") or []
        venue = _strip_tags(
            containers[0] if isinstance(containers, list) and containers else str(containers or "")
        )

        issns: list[str] = []
        for raw_code in item.get("ISSN") or []:
            norm = normalize_issn(str(raw_code or ""))
            if norm and norm not in issns:
                issns.append(norm)
        if fallback_issn:
            fb_norm = normalize_issn(fallback_issn)
            if fb_norm and fb_norm not in issns:
                issns.append(fb_norm)

        url = clean_whitespace(str(item.get("URL") or "")) or (f"https://doi.org/{doi}" if doi else "")
        pdf_url = ""
        for link in item.get("link") or []:
            if not isinstance(link, dict):
                continue
            ctype = str(link.get("content-type") or "").lower()
            href = clean_whitespace(str(link.get("URL") or ""))
            if href and ("pdf" in ctype or href.lower().endswith(".pdf")):
                pdf_url = href
                break

        citation_count = int(item.get("is-referenced-by-count") or 0)
        pub_date = _extract_date(item)

        papers.append(
            Paper(
                paper_id=make_paper_id(
                    doi=doi,
                    title=title,
                    fallback_source=SOURCE_CROSSREF,
                ),
                title=title,
                authors=authors,
                abstract=abstract,
                published_date=pub_date,
                source=SOURCE_CROSSREF,
                sources=[SOURCE_CROSSREF],
                url=url,
                pdf_url=pdf_url,
                doi=doi,
                venue=venue or "Crossref",
                issn=",".join(issns),
                citation_count=citation_count,
                topic_ids=[topic_id] if topic_id else [],
            )
        )

    return papers


class CrossrefFetcher(BaseFetcher):
    source_name = SOURCE_CROSSREF

    def fetch(
        self,
        query: str,
        *,
        max_results: int = 12,
        lookback_days: int = 180,
        topic_id: str | None = None,
        issns: list[str] | None = None,
    ) -> list[Paper]:
        q = clean_whitespace(query)
        clean_issns = [normalize_issn(c) for c in (issns or []) if normalize_issn(c)]
        rows = max(1, min(40, int(max_results)))
        start_date = lookback_start_date(lookback_days)
        today = today_iso()

        if clean_issns:
            return self._fetch_by_issns(
                clean_issns,
                query=q,
                rows=rows,
                start_date=start_date,
                today=today,
                topic_id=topic_id,
            )

        if not q:
            return []

        # Over-fetch candidates because Crossref query.title behaves as an OR query;
        # aggregator.filter_relevant_papers will then retain only truly matching works.
        fetch_rows = min(40, max(rows * 3, 24))
        params = {
            "query.title": q,
            "filter": f"from-pub-date:{start_date},until-pub-date:{today},type:journal-article",
            "sort": "score",
            "order": "desc",
            "rows": fetch_rows,
        }
        with build_http_client(timeout=22.0) as client:
            resp = client.get(CROSSREF_WORKS_URL, params=params)
            resp.raise_for_status()
            items = ((resp.json().get("message") or {}).get("items")) or []
            if not items:
                fallback = {
                    "query.title": q,
                    "filter": f"until-pub-date:{today},type:journal-article",
                    "sort": "score",
                    "order": "desc",
                    "rows": fetch_rows,
                }
                resp2 = client.get(CROSSREF_WORKS_URL, params=fallback)
                resp2.raise_for_status()
                items = ((resp2.json().get("message") or {}).get("items")) or []
            return parse_crossref_items(items, topic_id=topic_id)

    def _fetch_by_issns(
        self,
        issns: list[str],
        *,
        query: str,
        rows: int,
        start_date: str,
        today: str,
        topic_id: str | None,
    ) -> list[Paper]:
        per_issn = max(3, min(rows, max(4, (rows + len(issns) - 1) // len(issns) + 2)))
        fetch_rows = min(40, max(per_issn * 3, 18)) if query else per_issn
        collected: list[Paper] = []

        with build_http_client(timeout=22.0) as client:
            for issn in issns:
                url = CROSSREF_JOURNAL_URL.format(issn=issn)
                params: dict[str, object] = {
                    "filter": f"from-pub-date:{start_date},until-pub-date:{today}",
                    "sort": "score" if query else "published",
                    "order": "desc",
                    "rows": fetch_rows,
                }
                if query:
                    params["query.bibliographic"] = query

                resp = client.get(url, params=params)
                resp.raise_for_status()
                items = ((resp.json().get("message") or {}).get("items")) or []

                # Fallback without lookback cutoff for slower/quarterly journals
                if not items:
                    fb_params: dict[str, object] = {
                        "filter": f"until-pub-date:{today}",
                        "sort": "score" if query else "published",
                        "order": "desc",
                        "rows": fetch_rows,
                    }
                    if query:
                        fb_params["query.bibliographic"] = query
                    resp2 = client.get(url, params=fb_params)
                    resp2.raise_for_status()
                    items = ((resp2.json().get("message") or {}).get("items")) or []

                collected.extend(parse_crossref_items(items, topic_id=topic_id, fallback_issn=issn))

        return collected
