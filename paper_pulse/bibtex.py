from __future__ import annotations

import re
import unicodedata
from typing import Iterable

from .models import Paper, SOURCE_ARXIV

_STOPWORDS = {
    "a",
    "an",
    "the",
    "of",
    "for",
    "in",
    "on",
    "to",
    "with",
    "and",
    "or",
    "via",
    "from",
    "by",
    "toward",
    "towards",
    "using",
}


def _ascii_slug(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-zA-Z0-9]+", "", norm)


def _escape_bibtex(value: str) -> str:
    if not value:
        return ""
    # Protect common LaTeX special characters while keeping clean readability
    replacements = {
        "&": r"\&",
        "%": r"\%",
        "_": r"\_",
        "#": r"\#",
    }
    out = value.replace("{", r"\{").replace("}", r"\}")
    for k, v in replacements.items():
        out = out.replace(k, v)
    return out


def make_cite_key(paper: Paper) -> str:
    first_author = "unknown"
    if paper.authors:
        parts = paper.authors[0].replace(",", " ").split()
        if parts:
            # Handle "Last, First" vs "First Last"
            candidate = paper.authors[0].split(",")[0].strip() if "," in paper.authors[0] else parts[-1]
            slug = _ascii_slug(candidate).lower()
            if slug:
                first_author = slug

    year = paper.year or "nd"

    title_word = "paper"
    for raw in re.findall(r"[A-Za-z0-9]+", paper.title):
        lw = raw.lower()
        if lw not in _STOPWORDS and len(lw) >= 3:
            title_word = lw
            break

    return f"{first_author}{year}{title_word}"


def paper_to_bibtex(paper: Paper, include_abstract: bool = False) -> str:
    is_preprint_only = (
        paper.source == SOURCE_ARXIV
        and (not paper.venue or paper.venue.lower().startswith("arxiv"))
    )
    entry_type = "misc" if is_preprint_only else "article"
    cite_key = make_cite_key(paper)

    fields: list[tuple[str, str]] = [
        ("title", f"{{{_escape_bibtex(paper.title)}}}"),
    ]

    if paper.authors:
        author_str = " and ".join(_escape_bibtex(a) for a in paper.authors)
        fields.append(("author", author_str))

    if paper.year:
        fields.append(("year", paper.year))

    if entry_type == "article" and paper.venue:
        fields.append(("journal", _escape_bibtex(paper.venue)))
    elif paper.arxiv_id:
        fields.append(("howpublished", f"arXiv:{paper.arxiv_id}"))

    if paper.arxiv_id:
        fields.append(("eprint", paper.arxiv_id))
        fields.append(("archivePrefix", "arXiv"))
        if paper.categories:
            fields.append(("primaryClass", paper.categories[0]))

    if paper.doi:
        fields.append(("doi", paper.doi))
    if paper.pmid:
        fields.append(("pmid", paper.pmid))
    if paper.primary_link:
        fields.append(("url", paper.primary_link))
    if include_abstract and paper.abstract:
        fields.append(("abstract", _escape_bibtex(paper.abstract)))

    lines = [f"@{entry_type}{{{cite_key},"]
    for idx, (k, v) in enumerate(fields):
        comma = "," if idx < len(fields) - 1 else ""
        lines.append(f"  {k:<14} = {{{v}}}{comma}")
    lines.append("}")
    return "\n".join(lines)


def papers_to_bibtex(papers: Iterable[Paper], include_abstract: bool = False) -> str:
    seen_keys: dict[str, int] = {}
    entries: list[str] = []
    for paper in papers:
        raw = paper_to_bibtex(paper, include_abstract=include_abstract)
        first_line, rest = raw.split("\n", 1)
        m = re.match(r"^(@\w+\{)([^,]+)(,)$", first_line)
        if m:
            base_key = m.group(2)
            count = seen_keys.get(base_key, 0)
            seen_keys[base_key] = count + 1
            if count > 0:
                suffix = chr(ord("a") + min(count - 1, 25))
                first_line = f"{m.group(1)}{base_key}{suffix}{m.group(3)}"
            raw = f"{first_line}\n{rest}"
        entries.append(raw)
    return "\n\n".join(entries)
