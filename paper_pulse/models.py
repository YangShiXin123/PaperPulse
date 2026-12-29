from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

SOURCE_ARXIV = "arxiv"
SOURCE_OPENALEX = "openalex"
SOURCE_PUBMED = "pubmed"
SOURCE_CROSSREF = "crossref"
SOURCE_RSS = "rss"
KEYWORD_SOURCES: tuple[str, ...] = (
    SOURCE_ARXIV,
    SOURCE_OPENALEX,
    SOURCE_PUBMED,
    SOURCE_CROSSREF,
)
ALL_SOURCES: tuple[str, ...] = (
    SOURCE_ARXIV,
    SOURCE_OPENALEX,
    SOURCE_PUBMED,
    SOURCE_CROSSREF,
    SOURCE_RSS,
)

SOURCE_LABELS: dict[str, str] = {
    SOURCE_ARXIV: "arXiv",
    SOURCE_OPENALEX: "OpenAlex",
    SOURCE_PUBMED: "PubMed",
    SOURCE_CROSSREF: "Crossref",
    SOURCE_RSS: "RSS",
}

DESKTOP_MODE_DESKTOP = "desktop"
DESKTOP_MODE_NORMAL = "normal"
DESKTOP_MODE_TOP = "top"

AI_PROVIDER_PRESETS: dict[str, dict[str, str]] = {
    "DeepSeek": {
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
    },
    "OpenAI": {
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
    },
    "SiliconFlow (硅基流动)": {
        "base_url": "https://api.siliconflow.cn/v1",
        "model": "Qwen/Qwen2.5-7B-Instruct",
    },
    "阿里云百炼 (Qwen)": {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
    },
    "本地 Ollama": {
        "base_url": "http://localhost:11434/v1",
        "model": "qwen2.5:7b",
    },
    "自定义 (Custom)": {
        "base_url": "",
        "model": "",
    },
}

TOPIC_PALETTE: tuple[str, ...] = (
    "#5B8CFF",
    "#2CC59B",
    "#A67BFF",
    "#F59E0B",
    "#EC4899",
    "#06B6D4",
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def clean_whitespace(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).strip()


def normalize_doi(doi: str | None) -> str:
    if not doi:
        return ""
    val = doi.strip()
    val = re.sub(r"^https?://(dx\.)?doi\.org/", "", val, flags=re.IGNORECASE)
    val = re.sub(r"^doi:\s*", "", val, flags=re.IGNORECASE)
    return val.strip().lower()


def normalize_arxiv_id(arxiv_id: str | None) -> str:
    if not arxiv_id:
        return ""
    val = arxiv_id.strip()
    val = re.sub(r"^https?://arxiv\.org/(abs|pdf)/", "", val, flags=re.IGNORECASE)
    val = re.sub(r"\.pdf$", "", val, flags=re.IGNORECASE)
    val = re.sub(r"v\d+$", "", val)
    return val.strip()


def normalize_title(title: str | None) -> str:
    if not title:
        return ""
    lowered = clean_whitespace(title).lower()
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", lowered)


def make_paper_id(
    *,
    doi: str = "",
    arxiv_id: str = "",
    pmid: str = "",
    title: str = "",
    fallback_source: str = "paper",
) -> str:
    norm_doi = normalize_doi(doi)
    if norm_doi:
        return f"doi:{norm_doi}"
    norm_arxiv = normalize_arxiv_id(arxiv_id)
    if norm_arxiv:
        return f"arxiv:{norm_arxiv}"
    clean_pmid = clean_whitespace(pmid)
    if clean_pmid:
        return f"pmid:{clean_pmid}"
    norm_t = normalize_title(title)
    digest = hashlib.sha1((norm_t or str(uuid.uuid4())).encode("utf-8")).hexdigest()[:16]
    return f"{fallback_source}:{digest}"


@dataclass
class Paper:
    paper_id: str
    title: str
    title_zh: str = ""
    authors: list[str] = field(default_factory=list)
    abstract: str = ""
    abstract_zh: str = ""
    published_date: str = ""
    source: str = SOURCE_ARXIV
    sources: list[str] = field(default_factory=list)
    url: str = ""
    pdf_url: str = ""
    doi: str = ""
    arxiv_id: str = ""
    pmid: str = ""
    venue: str = ""
    issn: str = ""
    impact_factor: str = ""
    jcr_quartile: str = ""
    xr_rank: str = ""
    xr_category: str = ""
    citation_count: int = 0
    categories: list[str] = field(default_factory=list)
    topic_ids: list[str] = field(default_factory=list)
    fetched_at: str = field(default_factory=utc_now_iso)
    is_read: bool = False
    is_starred: bool = False
    is_new: bool = False
    ai_summary: str = ""

    def __post_init__(self) -> None:
        self.title = clean_whitespace(self.title)
        self.title_zh = clean_whitespace(self.title_zh)
        self.abstract = clean_whitespace(self.abstract)
        self.abstract_zh = clean_whitespace(self.abstract_zh)
        self.doi = normalize_doi(self.doi)
        self.arxiv_id = normalize_arxiv_id(self.arxiv_id)
        self.pmid = clean_whitespace(self.pmid)
        self.venue = clean_whitespace(self.venue)
        self.issn = clean_whitespace(self.issn)
        if not self.sources:
            self.sources = [self.source]
        elif self.source and self.source not in self.sources:
            self.sources = [self.source, *self.sources]

    @property
    def year(self) -> str:
        match = re.match(r"^(\d{4})", self.published_date or "")
        return match.group(1) if match else ""

    def short_authors(self, max_authors: int = 3) -> str:
        if not self.authors:
            return "Unknown authors"
        if len(self.authors) <= max_authors:
            return ", ".join(self.authors)
        return f"{', '.join(self.authors[:max_authors])} et al."

    @property
    def primary_link(self) -> str:
        if self.url:
            return self.url
        if self.doi:
            return f"https://doi.org/{self.doi}"
        if self.pdf_url:
            return self.pdf_url
        return ""

    def merge_from(self, other: Paper) -> None:
        """Merge richer metadata from a duplicate record into self."""
        for src in other.sources:
            if src not in self.sources:
                self.sources.append(src)
        for tid in other.topic_ids:
            if tid not in self.topic_ids:
                self.topic_ids.append(tid)
        for cat in other.categories:
            if cat not in self.categories:
                self.categories.append(cat)

        if len(other.abstract) > len(self.abstract):
            self.abstract = other.abstract
        if len(other.authors) > len(self.authors):
            self.authors = list(other.authors)
        if not self.pdf_url and other.pdf_url:
            self.pdf_url = other.pdf_url
        if not self.url and other.url:
            self.url = other.url
        if not self.doi and other.doi:
            self.doi = other.doi
        if not self.arxiv_id and other.arxiv_id:
            self.arxiv_id = other.arxiv_id
        if not self.pmid and other.pmid:
            self.pmid = other.pmid
        if (not self.venue or self.venue.startswith("arXiv:")) and other.venue:
            self.venue = other.venue
        if not self.title_zh and other.title_zh:
            self.title_zh = other.title_zh
        if not self.abstract_zh and other.abstract_zh:
            self.abstract_zh = other.abstract_zh
        if not self.issn and other.issn:
            self.issn = other.issn
        if not self.impact_factor and other.impact_factor:
            self.impact_factor = other.impact_factor
        if not self.jcr_quartile and other.jcr_quartile:
            self.jcr_quartile = other.jcr_quartile
        if not self.xr_rank and other.xr_rank:
            self.xr_rank = other.xr_rank
        if not self.xr_category and other.xr_category:
            self.xr_category = other.xr_category
        if other.citation_count > self.citation_count:
            self.citation_count = other.citation_count
        if len(other.published_date) > len(self.published_date):
            self.published_date = other.published_date


@dataclass
class TopicSubscription:
    topic_id: str
    name: str
    query: str
    query_en: str = ""
    exclude_terms: str = ""
    sources: list[str] = field(default_factory=lambda: list(KEYWORD_SOURCES))
    max_results: int = 12
    enabled: bool = True
    color: str = "#5B8CFF"
    issns: list[str] = field(default_factory=list)
    rss_urls: list[str] = field(default_factory=list)

    @classmethod
    def create(
        cls,
        name: str,
        query: str,
        sources: list[str] | None = None,
        max_results: int = 12,
        enabled: bool = True,
        color: str = "#5B8CFF",
        issns: list[str] | None = None,
        rss_urls: list[str] | None = None,
        query_en: str = "",
        exclude_terms: str = "",
    ) -> TopicSubscription:
        return cls(
            topic_id=uuid.uuid4().hex[:10],
            name=name.strip(),
            query=query.strip(),
            query_en=query_en.strip(),
            exclude_terms=exclude_terms.strip(),
            sources=list(sources) if sources else list(KEYWORD_SOURCES),
            max_results=max(1, min(50, int(max_results))),
            enabled=enabled,
            color=color,
            issns=[x.strip() for x in (issns or []) if x and x.strip()],
            rss_urls=[x.strip() for x in (rss_urls or []) if x and x.strip()],
        )

    def has_fetch_target(self) -> bool:
        return bool(self.query.strip() or self.query_en.strip() or self.issns or self.rss_urls)


@dataclass
class AISettings:
    provider_preset: str = "DeepSeek"
    base_url: str = "https://api.deepseek.com/v1"
    api_key: str = ""
    model: str = "deepseek-chat"
    temperature: float = 0.2
    custom_prompt: str = ""

    def is_configured(self) -> bool:
        if not self.base_url.strip() or not self.model.strip():
            return False
        # Local Ollama typically doesn't require a real API key.
        if "localhost" in self.base_url or "127.0.0.1" in self.base_url:
            return True
        return bool(self.api_key.strip())


@dataclass
class AppSettings:
    desktop_mode: str = DESKTOP_MODE_NORMAL
    opacity: float = 0.94
    theme: str = "dark"
    refresh_interval_minutes: int = 60
    lookback_days: int = 180
    edge_snap: bool = True
    edge_auto_hide: bool = False
    notify_new_papers: bool = True
    autostart: bool = False
    bilingual_titles: bool = True
    easyscholar_key: str = ""
    window_x: int = -1
    window_y: int = -1
    window_w: int = 440
    window_h: int = 720
    ai: AISettings = field(default_factory=AISettings)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> AppSettings:
        if not data:
            return cls()
        ai_raw = data.get("ai") or {}
        ai = AISettings(
            provider_preset=str(ai_raw.get("provider_preset", "DeepSeek")),
            base_url=str(ai_raw.get("base_url", "https://api.deepseek.com/v1")),
            api_key=str(ai_raw.get("api_key", "")),
            model=str(ai_raw.get("model", "deepseek-chat")),
            temperature=float(ai_raw.get("temperature", 0.2)),
            custom_prompt=str(ai_raw.get("custom_prompt", "")),
        )
        return cls(
            desktop_mode=str(data.get("desktop_mode", DESKTOP_MODE_NORMAL)),
            opacity=max(0.35, min(1.0, float(data.get("opacity", 0.94)))),
            theme=str(data.get("theme", "dark")),
            refresh_interval_minutes=max(5, int(data.get("refresh_interval_minutes", 60))),
            lookback_days=max(7, int(data.get("lookback_days", 180))),
            edge_snap=bool(data.get("edge_snap", True)),
            edge_auto_hide=bool(data.get("edge_auto_hide", False)),
            notify_new_papers=bool(data.get("notify_new_papers", True)),
            autostart=bool(data.get("autostart", False)),
            bilingual_titles=bool(data.get("bilingual_titles", True)),
            easyscholar_key=str(data.get("easyscholar_key", "")),
            window_x=int(data.get("window_x", -1)),
            window_y=int(data.get("window_y", -1)),
            window_w=max(360, int(data.get("window_w", 440))),
            window_h=max(480, int(data.get("window_h", 720))),
            ai=ai,
        )


def default_topics() -> list[TopicSubscription]:
    return [
        TopicSubscription(
            topic_id="topic_llm",
            name="LLM & Agents",
            query="large language model agent reasoning",
            sources=[SOURCE_ARXIV, SOURCE_OPENALEX],
            max_results=10,
            enabled=True,
            color="#5B8CFF",
        ),
        TopicSubscription(
            topic_id="topic_medimg",
            name="医学影像 AI",
            query="medical image segmentation foundation model",
            sources=[SOURCE_ARXIV, SOURCE_OPENALEX, SOURCE_PUBMED],
            max_results=10,
            enabled=True,
            color="#2CC59B",
        ),
    ]
