from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
import threading
import time

import httpx

from ..journal_metrics import normalize_issn
from ..models import (
    Paper,
    SOURCE_ARXIV,
    SOURCE_CROSSREF,
    SOURCE_LABELS,
    SOURCE_OPENALEX,
    SOURCE_PUBMED,
    SOURCE_RSS,
    TopicSubscription,
    normalize_title,
)
from ..translator import expand_search_queries
from .arxiv import ArxivFetcher
from .base import BaseFetcher
from .crossref import CrossrefFetcher
from .openalex import OpenAlexFetcher
from .pubmed import PubMedFetcher
from .rss import RssFetcher

FETCHER_REGISTRY: dict[str, BaseFetcher] = {
    SOURCE_ARXIV: ArxivFetcher(),
    SOURCE_OPENALEX: OpenAlexFetcher(),
    SOURCE_PUBMED: PubMedFetcher(),
    SOURCE_CROSSREF: CrossrefFetcher(),
    SOURCE_RSS: RssFetcher(),
}

# Polite per-source minimum spacing to avoid 429 rate limits when fanning out multi-term queries
_SOURCE_MIN_INTERVAL: dict[str, float] = {
    SOURCE_PUBMED: 0.65,
    SOURCE_ARXIV: 1.8,
    SOURCE_OPENALEX: 0.4,
    SOURCE_CROSSREF: 0.35,
    SOURCE_RSS: 0.25,
}
_SOURCE_LOCKS: dict[str, threading.Lock] = {src: threading.Lock() for src in FETCHER_REGISTRY}
_SOURCE_LAST_CALL: dict[str, float] = {}


@dataclass
class _FetchTask:
    source_name: str
    query: str
    topic_id: str | None
    max_results: int
    lookback_days: int
    issns: list[str] = field(default_factory=list)
    rss_urls: list[str] = field(default_factory=list)
    label_hint: str = ""


@dataclass
class FetchReport:
    papers: list[Paper] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    raw_count: int = 0


def deduplicate_papers(papers: list[Paper]) -> list[Paper]:
    by_id: dict[str, Paper] = {}
    title_index: dict[str, str] = {}

    for paper in papers:
        target: Paper | None = by_id.get(paper.paper_id)
        norm_t = normalize_title(paper.title)

        if target is None and norm_t and norm_t in title_index:
            target = by_id.get(title_index[norm_t])

        if target is not None:
            target.merge_from(paper)
            if norm_t and norm_t not in title_index:
                title_index[norm_t] = target.paper_id
        else:
            by_id[paper.paper_id] = paper
            if norm_t:
                title_index[norm_t] = paper.paper_id

    merged = list(by_id.values())
    merged.sort(key=lambda p: (p.published_date or "", p.citation_count), reverse=True)
    return merged


def _call_fetcher(task: _FetchTask) -> list[Paper]:
    fetcher = FETCHER_REGISTRY.get(task.source_name)
    if fetcher is None:
        return []
    if task.source_name == SOURCE_CROSSREF and isinstance(fetcher, CrossrefFetcher):
        return fetcher.fetch(
            task.query,
            max_results=task.max_results,
            lookback_days=task.lookback_days,
            topic_id=task.topic_id,
            issns=task.issns or None,
        )
    if task.source_name == SOURCE_RSS and isinstance(fetcher, RssFetcher):
        return fetcher.fetch(
            task.query,
            max_results=task.max_results,
            lookback_days=task.lookback_days,
            topic_id=task.topic_id,
            rss_urls=task.rss_urls or None,
        )
    return fetcher.fetch(
        task.query,
        max_results=task.max_results,
        lookback_days=task.lookback_days,
        topic_id=task.topic_id,
    )


def _execute_task(task: _FetchTask) -> list[Paper]:
    lock = _SOURCE_LOCKS.get(task.source_name)
    min_gap = _SOURCE_MIN_INTERVAL.get(task.source_name, 0.25)

    for attempt in range(2):
        if lock is not None:
            with lock:
                now = time.monotonic()
                wait_s = min_gap - (now - _SOURCE_LAST_CALL.get(task.source_name, 0.0))
                if wait_s > 0:
                    time.sleep(wait_s)
                try:
                    return _call_fetcher(task)
                except httpx.HTTPStatusError as exc:
                    if exc.response.status_code == 429 and attempt == 0:
                        _SOURCE_LAST_CALL[task.source_name] = time.monotonic() + 1.5
                        time.sleep(1.5)
                        continue
                    raise
                finally:
                    _SOURCE_LAST_CALL[task.source_name] = time.monotonic()
        return _call_fetcher(task)
    return []


def _run_tasks(
    tasks: list[_FetchTask],
    max_workers: int = 6,
) -> FetchReport:
    collected: list[Paper] = []
    errors: list[str] = []

    if not tasks:
        return FetchReport()

    with ThreadPoolExecutor(max_workers=min(max_workers, len(tasks))) as pool:
        future_map = {pool.submit(_execute_task, task): task for task in tasks}

        for fut in as_completed(future_map):
            task = future_map[fut]
            try:
                batch = fut.result()
                collected.extend(batch)
            except Exception as exc:  # noqa: BLE001
                label = SOURCE_LABELS.get(task.source_name, task.source_name)
                hint = (task.label_hint or task.query or "订阅")[:24]
                errors.append(f"{label}「{hint}」: {exc}")

    return FetchReport(
        papers=deduplicate_papers(collected),
        errors=errors,
        raw_count=len(collected),
    )


def fetch_topics(
    topics: list[TopicSubscription],
    *,
    lookback_days: int = 180,
) -> FetchReport:
    tasks: list[_FetchTask] = []
    for topic in topics:
        if not topic.enabled or not topic.has_fetch_target():
            continue

        effective_query = topic.query_en.strip() or topic.query.strip()
        sub_queries = expand_search_queries(effective_query) if effective_query else []
        per_q_max = (
            max(4, (topic.max_results + len(sub_queries) - 1) // len(sub_queries) + 1)
            if len(sub_queries) > 1
            else topic.max_results
        )

        for src in topic.sources:
            if src not in FETCHER_REGISTRY:
                continue
            if src == SOURCE_RSS:
                if topic.rss_urls:
                    per_rss = max(3, (topic.max_results + len(topic.rss_urls) - 1) // len(topic.rss_urls) + 1)
                    for rss_url in topic.rss_urls:
                        tasks.append(
                            _FetchTask(
                                source_name=SOURCE_RSS,
                                query="",
                                topic_id=topic.topic_id,
                                max_results=per_rss,
                                lookback_days=lookback_days,
                                rss_urls=[rss_url],
                                label_hint=topic.name or rss_url,
                            )
                        )
            elif src == SOURCE_CROSSREF:
                if sub_queries:
                    for sq in sub_queries:
                        tasks.append(
                            _FetchTask(
                                source_name=SOURCE_CROSSREF,
                                query=sq,
                                topic_id=topic.topic_id,
                                max_results=per_q_max,
                                lookback_days=lookback_days,
                                issns=list(topic.issns),
                                label_hint=f"{topic.name}:{sq}" if topic.name else sq,
                            )
                        )
                elif topic.issns:
                    tasks.append(
                        _FetchTask(
                            source_name=SOURCE_CROSSREF,
                            query="",
                            topic_id=topic.topic_id,
                            max_results=topic.max_results,
                            lookback_days=lookback_days,
                            issns=list(topic.issns),
                            label_hint=topic.name or ",".join(topic.issns),
                        )
                    )
            elif sub_queries:
                for sq in sub_queries:
                    tasks.append(
                        _FetchTask(
                            source_name=src,
                            query=sq,
                            topic_id=topic.topic_id,
                            max_results=per_q_max,
                            lookback_days=lookback_days,
                            label_hint=sq,
                        )
                    )
    return _run_tasks(tasks)


def fetch_ad_hoc(
    query: str,
    sources: list[str],
    *,
    max_results: int = 12,
    lookback_days: int = 180,
) -> FetchReport:
    q = (query or "").strip()
    if not q:
        return FetchReport()

    # Smart shortcuts: pasting an RSS URL or a bare ISSN immediately queries RSS / Crossref!
    if q.startswith(("http://", "https://")):
        return _run_tasks(
            [
                _FetchTask(
                    source_name=SOURCE_RSS,
                    query="",
                    topic_id=None,
                    max_results=max_results,
                    lookback_days=lookback_days,
                    rss_urls=[q],
                    label_hint=q,
                )
            ]
        )

    maybe_issn = normalize_issn(q)
    if maybe_issn and len(q) <= 10:
        return _run_tasks(
            [
                _FetchTask(
                    source_name=SOURCE_CROSSREF,
                    query="",
                    topic_id=None,
                    max_results=max_results,
                    lookback_days=lookback_days,
                    issns=[maybe_issn],
                    label_hint=maybe_issn,
                )
            ]
        )

    sub_queries = expand_search_queries(q)
    if not sub_queries:
        return FetchReport()
    per_q_max = (
        max(4, (max_results + len(sub_queries) - 1) // len(sub_queries) + 1)
        if len(sub_queries) > 1
        else max_results
    )

    tasks = [
        _FetchTask(
            source_name=src,
            query=sq,
            topic_id=None,
            max_results=per_q_max,
            lookback_days=lookback_days,
            label_hint=sq,
        )
        for src in sources
        if src in FETCHER_REGISTRY and src != SOURCE_RSS
        for sq in sub_queries
    ]
    return _run_tasks(tasks)
