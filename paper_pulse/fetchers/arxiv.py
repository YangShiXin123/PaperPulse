from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from ..models import (
    Paper,
    SOURCE_ARXIV,
    clean_whitespace,
    make_paper_id,
    normalize_arxiv_id,
    normalize_doi,
)
from .base import BaseFetcher, build_http_client

ARXIV_API_URL = "https://export.arxiv.org/api/query"
ATOM_NS = "{http://www.w3.org/2005/Atom}"
ARXIV_NS = "{http://arxiv.org/schemas/atom}"

_EXPLICIT_ARXIV_SYNTAX = re.compile(r"\b(ti|au|abs|co|jr|cat|rn|id|all):|\b(AND|OR|ANDNOT)\b")


def _is_short_phrase(q: str) -> bool:
    if '"' in q or _EXPLICIT_ARXIV_SYNTAX.search(q):
        return False
    words = q.split()
    return 2 <= len(words) <= 3


def build_arxiv_query(raw_query: str, *, exact_phrase: bool = True) -> str:
    q = clean_whitespace(raw_query)
    if not q:
        return '(ti:"machine learning" OR abs:"machine learning")'
    if _EXPLICIT_ARXIV_SYNTAX.search(q):
        return q

    if exact_phrase and _is_short_phrase(q):
        return f'(ti:"{q}" OR abs:"{q}")'

    # Preserve quoted phrases, AND-join individual tokens across title & abstract (avoiding noisy all:)
    tokens = re.findall(r'"[^"]+"|\S+', q)
    parts: list[str] = []
    for tok in tokens:
        if tok.startswith('"') and tok.endswith('"'):
            parts.append(f"(ti:{tok} OR abs:{tok})")
        else:
            cleaned = tok.strip(",;")
            if cleaned:
                parts.append(f"(ti:{cleaned} OR abs:{cleaned})")
    return " AND ".join(parts) if parts else f"(ti:{q} OR abs:{q})"


def parse_arxiv_feed(xml_text: str, topic_id: str | None = None) -> list[Paper]:
    root = ET.fromstring(xml_text)
    papers: list[Paper] = []

    for entry in root.findall(f"{ATOM_NS}entry"):
        raw_id = (entry.findtext(f"{ATOM_NS}id") or "").strip()
        title = clean_whitespace(entry.findtext(f"{ATOM_NS}title") or "")
        if not title:
            continue

        abstract = clean_whitespace(entry.findtext(f"{ATOM_NS}summary") or "")
        published_raw = (entry.findtext(f"{ATOM_NS}published") or "").strip()
        published_date = published_raw[:10] if len(published_raw) >= 10 else published_raw

        authors: list[str] = []
        for author_el in entry.findall(f"{ATOM_NS}author"):
            name = clean_whitespace(author_el.findtext(f"{ATOM_NS}name") or "")
            if name:
                authors.append(name)

        arxiv_id = normalize_arxiv_id(raw_id)
        doi = normalize_doi(entry.findtext(f"{ARXIV_NS}doi") or "")
        journal_ref = clean_whitespace(entry.findtext(f"{ARXIV_NS}journal_ref") or "")

        categories: list[str] = []
        primary_cat_el = entry.find(f"{ARXIV_NS}primary_category")
        if primary_cat_el is not None and primary_cat_el.attrib.get("term"):
            categories.append(primary_cat_el.attrib["term"])
        for cat_el in entry.findall(f"{ATOM_NS}category"):
            term = cat_el.attrib.get("term", "").strip()
            if term and term not in categories:
                categories.append(term)

        url = f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else raw_id
        pdf_url = ""
        for link_el in entry.findall(f"{ATOM_NS}link"):
            href = (link_el.attrib.get("href") or "").strip()
            title_attr = (link_el.attrib.get("title") or "").lower()
            type_attr = (link_el.attrib.get("type") or "").lower()
            if title_attr == "pdf" or type_attr == "application/pdf":
                pdf_url = href.replace("http://", "https://")
                break
        if not pdf_url and arxiv_id:
            pdf_url = f"https://arxiv.org/pdf/{arxiv_id}.pdf"

        venue = journal_ref or (f"arXiv:{categories[0]}" if categories else "arXiv")

        paper = Paper(
            paper_id=make_paper_id(
                doi=doi,
                arxiv_id=arxiv_id,
                title=title,
                fallback_source=SOURCE_ARXIV,
            ),
            title=title,
            authors=authors,
            abstract=abstract,
            published_date=published_date,
            source=SOURCE_ARXIV,
            sources=[SOURCE_ARXIV],
            url=url,
            pdf_url=pdf_url,
            doi=doi,
            arxiv_id=arxiv_id,
            venue=venue,
            categories=categories,
            topic_ids=[topic_id] if topic_id else [],
        )
        papers.append(paper)

    return papers


class ArxivFetcher(BaseFetcher):
    source_name = SOURCE_ARXIV

    def fetch(
        self,
        query: str,
        *,
        max_results: int = 12,
        lookback_days: int = 180,
        topic_id: str | None = None,
    ) -> list[Paper]:
        q = clean_whitespace(query)
        limit = max(1, min(50, int(max_results)))
        search_query = build_arxiv_query(q, exact_phrase=True)
        params = {
            "search_query": search_query,
            "start": 0,
            "max_results": limit,
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        }
        with build_http_client(timeout=22.0) as client:
            resp = client.get(ARXIV_API_URL, params=params)
            resp.raise_for_status()
            papers = parse_arxiv_feed(resp.text, topic_id=topic_id)
            if len(papers) < 2 and _is_short_phrase(q):
                fb_query = build_arxiv_query(q, exact_phrase=False)
                if fb_query != search_query:
                    resp2 = client.get(
                        ARXIV_API_URL,
                        params={**params, "search_query": fb_query},
                    )
                    resp2.raise_for_status()
                    fb_papers = parse_arxiv_feed(resp2.text, topic_id=topic_id)
                    seen = {p.paper_id for p in papers}
                    papers.extend(p for p in fb_papers if p.paper_id not in seen)
            return papers[:limit]
