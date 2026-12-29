from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from ..models import (
    Paper,
    SOURCE_PUBMED,
    clean_whitespace,
    make_paper_id,
    normalize_doi,
)
from .base import BaseFetcher, build_http_client

PUBMED_ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
PUBMED_EFETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"

_MONTH_MAP = {
    "jan": "01",
    "feb": "02",
    "mar": "03",
    "apr": "04",
    "may": "05",
    "jun": "06",
    "jul": "07",
    "aug": "08",
    "sep": "09",
    "oct": "10",
    "nov": "11",
    "dec": "12",
}


def _parse_month(raw: str | None) -> str:
    if not raw:
        return "01"
    s = raw.strip()
    if s.isdigit():
        return f"{max(1, min(12, int(s))):02d}"
    return _MONTH_MAP.get(s[:3].lower(), "01")


def _parse_day(raw: str | None) -> str:
    if not raw:
        return "01"
    s = raw.strip()
    if s.isdigit():
        return f"{max(1, min(31, int(s))):02d}"
    return "01"


def _extract_pubmed_date(article_el: ET.Element) -> str:
    # 1. Electronic ArticleDate (usually full YYYY-MM-DD)
    for ad in article_el.findall("./MedlineCitation/Article/ArticleDate"):
        year = (ad.findtext("Year") or "").strip()
        if year.isdigit():
            month = _parse_month(ad.findtext("Month"))
            day = _parse_day(ad.findtext("Day"))
            return f"{year}-{month}-{day}"

    # 2. Journal PubDate
    pub_date = article_el.find("./MedlineCitation/Article/Journal/JournalIssue/PubDate")
    if pub_date is not None:
        year = (pub_date.findtext("Year") or "").strip()
        if year.isdigit():
            month_txt = pub_date.findtext("Month")
            day_txt = pub_date.findtext("Day")
            if month_txt:
                return f"{year}-{_parse_month(month_txt)}-{_parse_day(day_txt)}"
            return f"{year}-01-01"
        medline_date = (pub_date.findtext("MedlineDate") or "").strip()
        m = re.search(r"(\d{4})", medline_date)
        if m:
            return f"{m.group(1)}-01-01"

    # 3. Pubmed history fallback
    for hist in article_el.findall("./PubmedData/History/PubMedPubDate"):
        if hist.attrib.get("PubStatus") in ("pubmed", "entrez", "medline"):
            year = (hist.findtext("Year") or "").strip()
            if year.isdigit():
                return f"{year}-{_parse_month(hist.findtext('Month'))}-{_parse_day(hist.findtext('Day'))}"
    return ""


def parse_pubmed_xml(xml_text: str, topic_id: str | None = None) -> list[Paper]:
    root = ET.fromstring(xml_text)
    papers: list[Paper] = []

    for article_el in root.findall(".//PubmedArticle"):
        pmid = clean_whitespace(article_el.findtext("./MedlineCitation/PMID") or "")
        title_el = article_el.find("./MedlineCitation/Article/ArticleTitle")
        title = clean_whitespace("".join(title_el.itertext())) if title_el is not None else ""
        if not title:
            continue
        title = title.rstrip(".")

        abstract_parts: list[str] = []
        for ab_el in article_el.findall("./MedlineCitation/Article/Abstract/AbstractText"):
            chunk = clean_whitespace("".join(ab_el.itertext()))
            if not chunk:
                continue
            label = (ab_el.attrib.get("Label") or "").strip()
            if label and label.upper() != "UNLABELLED":
                abstract_parts.append(f"{label}: {chunk}")
            else:
                abstract_parts.append(chunk)
        abstract = " ".join(abstract_parts)

        authors: list[str] = []
        for author_el in article_el.findall("./MedlineCitation/Article/AuthorList/Author"):
            collective = clean_whitespace(author_el.findtext("CollectiveName") or "")
            if collective:
                authors.append(collective)
                continue
            fore = clean_whitespace(author_el.findtext("ForeName") or "")
            last = clean_whitespace(author_el.findtext("LastName") or "")
            full = f"{fore} {last}".strip() if fore else last
            if full:
                authors.append(full)

        venue = clean_whitespace(
            article_el.findtext("./MedlineCitation/Article/Journal/Title")
            or article_el.findtext("./MedlineCitation/Article/Journal/ISOAbbreviation")
            or "PubMed"
        )

        issns: list[str] = []
        for issn_el in article_el.findall("./MedlineCitation/Article/Journal/ISSN"):
            val = clean_whitespace(issn_el.text or "")
            if val and val not in issns:
                issns.append(val)
        linking_issn = clean_whitespace(
            article_el.findtext("./MedlineCitation/MedlineJournalInfo/ISSNLinking") or ""
        )
        if linking_issn and linking_issn not in issns:
            issns.append(linking_issn)

        doi = ""
        pmc_id = ""
        for aid_el in article_el.findall("./PubmedData/ArticleIdList/ArticleId"):
            id_type = (aid_el.attrib.get("IdType") or "").lower()
            val = clean_whitespace(aid_el.text or "")
            if id_type == "doi" and val:
                doi = normalize_doi(val)
            elif id_type == "pmc" and val:
                pmc_id = val

        categories: list[str] = []
        for kw_el in article_el.findall("./MedlineCitation/KeywordList/Keyword"):
            kw = clean_whitespace("".join(kw_el.itertext()))
            if kw and kw not in categories and len(categories) < 5:
                categories.append(kw)

        url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else (f"https://doi.org/{doi}" if doi else "")
        pdf_url = f"https://pmc.ncbi.nlm.nih.gov/articles/{pmc_id}/" if pmc_id else ""

        paper = Paper(
            paper_id=make_paper_id(
                doi=doi,
                pmid=pmid,
                title=title,
                fallback_source=SOURCE_PUBMED,
            ),
            title=title,
            authors=authors,
            abstract=abstract,
            published_date=_extract_pubmed_date(article_el),
            source=SOURCE_PUBMED,
            sources=[SOURCE_PUBMED],
            url=url,
            pdf_url=pdf_url,
            doi=doi,
            pmid=pmid,
            venue=venue,
            issn=",".join(issns),
            categories=categories,
            topic_ids=[topic_id] if topic_id else [],
        )
        papers.append(paper)

    return papers


_PUBMED_EXPLICIT_RE = re.compile(r"\[[^\]]+\]|\b(AND|OR|NOT)\b")


def build_pubmed_term(raw_query: str, *, exact_phrase: bool = True) -> str:
    q = clean_whitespace(raw_query)
    if not q or _PUBMED_EXPLICIT_RE.search(q):
        return q
    if '"' not in q and exact_phrase and 2 <= len(q.split()) <= 3:
        return f'"{q}"[tiab]'
    tokens = re.findall(r'"[^"]+"|\S+', q)
    parts: list[str] = []
    for tok in tokens:
        cleaned = tok.strip(",;")
        if cleaned:
            parts.append(f"{cleaned}[tiab]")
    return " AND ".join(parts) if parts else f"{q}[tiab]"


class PubMedFetcher(BaseFetcher):
    source_name = SOURCE_PUBMED

    def fetch(
        self,
        query: str,
        *,
        max_results: int = 12,
        lookback_days: int = 180,
        topic_id: str | None = None,
    ) -> list[Paper]:
        q = clean_whitespace(query)
        if not q:
            return []

        retmax = max(1, min(50, int(max_results)))
        is_short_phrase = (
            '"' not in q and not _PUBMED_EXPLICIT_RE.search(q) and 2 <= len(q.split()) <= 3
        )
        primary_term = build_pubmed_term(q, exact_phrase=True)

        def _esearch(client, term: str, with_reldate: bool) -> list[str]:
            params: dict[str, object] = {
                "db": "pubmed",
                "term": term,
                "retmax": retmax,
                "sort": "pub_date",
                "retmode": "json",
            }
            if with_reldate:
                params["reldate"] = max(1, int(lookback_days))
                params["datetype"] = "pdat"
            resp = client.get(PUBMED_ESEARCH_URL, params=params)
            resp.raise_for_status()
            return (resp.json().get("esearchresult") or {}).get("idlist") or []

        with build_http_client(timeout=22.0) as client:
            id_list = _esearch(client, primary_term, with_reldate=True)
            if not id_list:
                id_list = _esearch(client, primary_term, with_reldate=False)
            if len(id_list) < 2 and is_short_phrase:
                fb_term = build_pubmed_term(q, exact_phrase=False)
                fb_ids = _esearch(client, fb_term, with_reldate=True) or _esearch(
                    client, fb_term, with_reldate=False
                )
                for pid in fb_ids:
                    if pid not in id_list:
                        id_list.append(pid)
                id_list = id_list[:retmax]

            if not id_list:
                return []

            efetch_params = {
                "db": "pubmed",
                "id": ",".join(id_list),
                "retmode": "xml",
            }
            efetch_resp = client.get(PUBMED_EFETCH_URL, params=efetch_params)
            efetch_resp.raise_for_status()
            return parse_pubmed_xml(efetch_resp.text, topic_id=topic_id)
