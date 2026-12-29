from __future__ import annotations

import re
from typing import Any

from ..models import (
    Paper,
    SOURCE_OPENALEX,
    clean_whitespace,
    make_paper_id,
    normalize_arxiv_id,
    normalize_doi,
)
from .base import BaseFetcher, build_http_client, lookback_start_date, today_iso

OPENALEX_WORKS_URL = "https://api.openalex.org/works"


def reconstruct_abstract(inverted_index: dict[str, list[int]] | None) -> str:
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""
    positioned: list[tuple[int, str]] = []
    for word, positions in inverted_index.items():
        if not isinstance(positions, list):
            continue
        for pos in positions:
            if isinstance(pos, int):
                positioned.append((pos, word))
    if not positioned:
        return ""
    positioned.sort(key=lambda item: item[0])
    return clean_whitespace(" ".join(word for _, word in positioned))


def _sanitize_filter_query(query: str) -> str:
    # OpenAlex filter expressions split clauses on commas and pipes.
    cleaned = query.replace(",", " ").replace("|", " ")
    return clean_whitespace(cleaned)


def parse_openalex_response(payload: dict[str, Any], topic_id: str | None = None) -> list[Paper]:
    results = payload.get("results") or []
    papers: list[Paper] = []

    for work in results:
        title = clean_whitespace(work.get("display_name") or work.get("title") or "")
        if not title:
            continue

        ids = work.get("ids") or {}
        doi = normalize_doi(work.get("doi") or ids.get("doi") or "")

        pmid_raw = str(ids.get("pmid") or "")
        pmid = re.sub(r"^https?://pubmed\.ncbi\.nlm\.nih\.gov/", "", pmid_raw).strip("/")

        primary_loc = work.get("primary_location") or {}
        best_oa = work.get("best_oa_location") or {}
        oa_info = work.get("open_access") or {}

        landing_url = (
            primary_loc.get("landing_page_url")
            or best_oa.get("landing_page_url")
            or (f"https://doi.org/{doi}" if doi else "")
            or str(work.get("id") or "")
        )
        pdf_url = (
            best_oa.get("pdf_url")
            or primary_loc.get("pdf_url")
            or (oa_info.get("oa_url") if str(oa_info.get("oa_url") or "").lower().endswith(".pdf") else "")
            or ""
        )

        arxiv_id = ""
        for candidate in (landing_url, pdf_url, doi):
            if candidate and "arxiv" in candidate.lower():
                m = re.search(r"(\d{4}\.\d{4,5}(?:v\d+)?)", candidate)
                if m:
                    arxiv_id = normalize_arxiv_id(m.group(1))
                    break

        authors: list[str] = []
        for authorship in work.get("authorships") or []:
            author_obj = authorship.get("author") or {}
            name = clean_whitespace(author_obj.get("display_name") or "")
            if name:
                authors.append(name)

        source_obj = primary_loc.get("source") or {}
        venue = clean_whitespace(source_obj.get("display_name") or "")
        if not venue and best_oa.get("source"):
            venue = clean_whitespace((best_oa.get("source") or {}).get("display_name") or "")

        issns: list[str] = []
        for src_cand in (source_obj, best_oa.get("source") or {}):
            if not isinstance(src_cand, dict):
                continue
            issn_l = clean_whitespace(str(src_cand.get("issn_l") or ""))
            if issn_l and issn_l not in issns:
                issns.append(issn_l)
            for code in src_cand.get("issn") or []:
                c = clean_whitespace(str(code or ""))
                if c and c not in issns:
                    issns.append(c)

        pub_date = str(work.get("publication_date") or "")[:10]
        if not pub_date and work.get("publication_year"):
            pub_date = str(work.get("publication_year"))

        abstract = reconstruct_abstract(work.get("abstract_inverted_index"))
        citation_count = int(work.get("cited_by_count") or 0)

        categories: list[str] = []
        primary_topic = work.get("primary_topic") or {}
        if primary_topic.get("display_name"):
            categories.append(clean_whitespace(primary_topic["display_name"]))
        for concept in (work.get("topics") or [])[:3]:
            cname = clean_whitespace(concept.get("display_name") or "")
            if cname and cname not in categories:
                categories.append(cname)

        paper = Paper(
            paper_id=make_paper_id(
                doi=doi,
                arxiv_id=arxiv_id,
                pmid=pmid,
                title=title,
                fallback_source=SOURCE_OPENALEX,
            ),
            title=title,
            authors=authors,
            abstract=abstract,
            published_date=pub_date,
            source=SOURCE_OPENALEX,
            sources=[SOURCE_OPENALEX],
            url=landing_url,
            pdf_url=pdf_url,
            doi=doi,
            arxiv_id=arxiv_id,
            pmid=pmid,
            venue=venue or "OpenAlex",
            issn=",".join(issns),
            citation_count=citation_count,
            categories=categories,
            topic_ids=[topic_id] if topic_id else [],
        )
        papers.append(paper)

    return papers


class OpenAlexFetcher(BaseFetcher):
    source_name = SOURCE_OPENALEX

    def fetch(
        self,
        query: str,
        *,
        max_results: int = 12,
        lookback_days: int = 180,
        topic_id: str | None = None,
    ) -> list[Paper]:
        q = _sanitize_filter_query(query)
        if not q:
            return []

        per_page = max(1, min(50, int(max_results)))
        today = today_iso()
        start_date = lookback_start_date(lookback_days)

        select_fields = (
            "id,doi,ids,title,display_name,publication_date,publication_year,"
            "authorships,primary_location,best_oa_location,open_access,"
            "abstract_inverted_index,cited_by_count,primary_topic,topics"
        )

        with build_http_client(timeout=22.0) as client:
            is_short_phrase = (
                '"' not in q
                and not re.search(r"\b(AND|OR|NOT)\b", q)
                and 2 <= len(q.split()) <= 3
            )
            primary_q = f'"{q}"' if is_short_phrase else q

            def _run(search_expr: str, with_lookback: bool) -> list[Paper]:
                flt = f"title_and_abstract.search:{search_expr},to_publication_date:{today}"
                if with_lookback:
                    flt = (
                        f"title_and_abstract.search:{search_expr},"
                        f"from_publication_date:{start_date},"
                        f"to_publication_date:{today}"
                    )
                resp = client.get(
                    OPENALEX_WORKS_URL,
                    params={
                        "filter": flt,
                        "sort": "publication_date:desc",
                        "per-page": per_page,
                        "select": select_fields,
                    },
                )
                resp.raise_for_status()
                return parse_openalex_response(resp.json(), topic_id=topic_id)

            papers = _run(primary_q, with_lookback=True)
            if not papers:
                papers = _run(primary_q, with_lookback=False)
            if len(papers) < 2 and is_short_phrase:
                fb = _run(q, with_lookback=True)
                if not fb:
                    fb = _run(q, with_lookback=False)
                seen = {p.paper_id for p in papers}
                papers.extend(p for p in fb if p.paper_id not in seen)

        return papers[:per_page]
