from __future__ import annotations

from PySide6.QtCore import QThread, Signal

from ..ai_service import summarize_paper
from ..fetchers import fetch_ad_hoc, fetch_topics
from ..journal_metrics import get_journal_metrics_service
from ..models import AISettings, Paper, TopicSubscription
from ..storage import PaperStorage
from ..translator import (
    enrich_papers_titles_zh,
    extract_zh_title_from_summary,
    translate_abstract_to_zh,
)


def _enrich_paper_batch(
    papers: list[Paper],
    *,
    storage: PaperStorage | None,
    bilingual_titles: bool,
    easyscholar_key: str,
) -> None:
    metrics_svc = get_journal_metrics_service()
    need_translate: list[Paper] = []
    for paper in papers:
        # Reuse cached title_zh if already stored locally
        if storage is not None and not paper.title_zh:
            existing = storage.get_paper(paper.paper_id)
            if existing and existing.title_zh:
                paper.title_zh = existing.title_zh
        metrics_svc.enrich_paper(paper, easyscholar_key=easyscholar_key)
        if bilingual_titles and not paper.title_zh:
            need_translate.append(paper)
    if bilingual_titles and need_translate:
        enrich_papers_titles_zh(need_translate)


class SyncWorker(QThread):
    """Fetch all enabled subscriptions in the background and persist into SQLite."""

    finished_sync = Signal(int, int, list)  # new_count, total_merged, errors

    def __init__(
        self,
        storage: PaperStorage,
        topics: list[TopicSubscription],
        lookback_days: int,
        *,
        bilingual_titles: bool = True,
        easyscholar_key: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._storage = storage
        self._topics = list(topics)
        self._lookback_days = lookback_days
        self._bilingual_titles = bilingual_titles
        self._easyscholar_key = easyscholar_key

    def run(self) -> None:
        try:
            report = fetch_topics(self._topics, lookback_days=self._lookback_days)
            _enrich_paper_batch(
                report.papers,
                storage=self._storage,
                bilingual_titles=self._bilingual_titles,
                easyscholar_key=self._easyscholar_key,
            )
            new_count, total = self._storage.upsert_papers(
                report.papers,
                reset_new_flags=True,
            )
            self.finished_sync.emit(new_count, total, report.errors)
        except Exception as exc:  # noqa: BLE001
            self.finished_sync.emit(0, 0, [f"同步异常：{exc}"])


class AdHocSearchWorker(QThread):
    """Run an on-demand live search across selected sources without modifying subscriptions."""

    finished_search = Signal(str, list, list)  # query, list[Paper], errors

    def __init__(
        self,
        query: str,
        sources: list[str],
        *,
        max_results: int = 12,
        lookback_days: int = 180,
        bilingual_titles: bool = True,
        easyscholar_key: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._query = query
        self._sources = list(sources)
        self._max_results = max_results
        self._lookback_days = lookback_days
        self._bilingual_titles = bilingual_titles
        self._easyscholar_key = easyscholar_key

    def run(self) -> None:
        try:
            report = fetch_ad_hoc(
                self._query,
                self._sources,
                max_results=self._max_results,
                lookback_days=self._lookback_days,
            )
            _enrich_paper_batch(
                report.papers,
                storage=None,
                bilingual_titles=self._bilingual_titles,
                easyscholar_key=self._easyscholar_key,
            )
            self.finished_search.emit(self._query, report.papers, report.errors)
        except Exception as exc:  # noqa: BLE001
            self.finished_search.emit(self._query, [], [f"实时检索异常：{exc}"])


class EnrichExistingWorker(QThread):
    """Backfill bilingual titles and journal metrics for previously cached papers."""

    finished_enrich = Signal(int)  # updated_count

    def __init__(
        self,
        storage: PaperStorage,
        *,
        bilingual_titles: bool = True,
        easyscholar_key: str = "",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._storage = storage
        self._bilingual_titles = bilingual_titles
        self._easyscholar_key = easyscholar_key

    def run(self) -> None:
        updated = 0
        try:
            papers = self._storage.list_papers_needing_enrichment(limit=100)
            if not papers:
                self.finished_enrich.emit(0)
                return
            metrics_svc = get_journal_metrics_service()
            if self._bilingual_titles:
                enrich_papers_titles_zh(papers)
            for p in papers:
                metrics_changed = metrics_svc.enrich_paper(p, easyscholar_key=self._easyscholar_key)
                if metrics_changed or p.title_zh:
                    self._storage.update_enrichment(
                        p.paper_id,
                        title_zh=p.title_zh or None,
                        impact_factor=p.impact_factor or None,
                        jcr_quartile=p.jcr_quartile or None,
                        xr_rank=p.xr_rank or None,
                        xr_category=p.xr_category or None,
                    )
                    updated += 1
        except Exception:  # noqa: BLE001
            pass
        self.finished_enrich.emit(updated)


class AISummaryWorker(QThread):
    """Call OpenAI-compatible API for Chinese translation + bullet summary and cache to SQLite."""

    finished_ok = Signal(str, str)  # paper_id, summary_md
    finished_err = Signal(str, str)  # paper_id, error_msg

    def __init__(
        self,
        storage: PaperStorage,
        paper: Paper,
        ai_settings: AISettings,
        *,
        persist: bool = True,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._storage = storage
        self._paper = paper
        self._ai_settings = ai_settings
        self._persist = persist

    def run(self) -> None:
        try:
            summary = summarize_paper(self._paper, self._ai_settings)
            if self._persist:
                self._storage.save_ai_summary(self._paper.paper_id, summary)
                zh_from_ai = extract_zh_title_from_summary(summary)
                if zh_from_ai:
                    self._paper.title_zh = zh_from_ai
                    self._storage.update_enrichment(self._paper.paper_id, title_zh=zh_from_ai)
            self.finished_ok.emit(self._paper.paper_id, summary)
        except Exception as exc:  # noqa: BLE001
            self.finished_err.emit(self._paper.paper_id, str(exc))


class AbstractTranslateWorker(QThread):
    """Free no-key English->Chinese abstract translator with SQLite caching."""

    finished_ok = Signal(str, str)  # paper_id, abstract_zh
    finished_err = Signal(str, str)  # paper_id, error_msg

    def __init__(
        self,
        storage: PaperStorage,
        paper: Paper,
        *,
        persist: bool = True,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._storage = storage
        self._paper = paper
        self._persist = persist

    def run(self) -> None:
        try:
            zh = translate_abstract_to_zh(self._paper.abstract)
            if not zh:
                raise RuntimeError("翻译结果为空，请稍后重试。")
            if self._persist:
                self._storage.save_abstract_zh(self._paper.paper_id, zh)
            self.finished_ok.emit(self._paper.paper_id, zh)
        except Exception as exc:  # noqa: BLE001
            self.finished_err.emit(self._paper.paper_id, str(exc))
