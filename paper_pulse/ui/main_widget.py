from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QRect, Qt, QTimer, QUrl
from PySide6.QtGui import QCloseEvent, QDesktopServices, QGuiApplication, QMouseEvent, QResizeEvent
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QMessageBox, QPushButton, QSizePolicy, QWidget

from .. import ONLINE_MANUAL_URL, RELEASES_PAGE_URL, __version__
from ..bibtex import paper_to_bibtex, papers_to_bibtex
from ..journal_metrics import normalize_issn
from ..models import (
    DESKTOP_MODE_DESKTOP,
    DESKTOP_MODE_NORMAL,
    DESKTOP_MODE_TOP,
    KEYWORD_SOURCES,
    Paper,
    SOURCE_CROSSREF,
    SOURCE_RSS,
    TOPIC_PALETTE,
    TopicSubscription,
)
from ..storage import PaperStorage, get_app_dir
from ..translator import has_chinese, try_expand_search_queries_offline
from ..updater import ReleaseInfo
from ..win_desktop import (
    is_autostart_enabled,
    patch_windowposchanging_to_bottom,
    send_window_to_bottom,
    set_autostart,
)
from .about_dialog import AboutDialog
from .detail_panel import PaperDetailWindow
from .main_widget_ui import MainWidgetUIMixin
from .paper_card import PaperCard
from .settings_dialog import SettingsDialog
from .theme import build_app_icon, build_stylesheet
from .tray_and_dock import EdgeDockController, TrayController
from .update_dialog import UpdateCheckWorker, UpdateDialog
from .workers import (
    AISummaryWorker,
    AbstractTranslateWorker,
    AdHocSearchWorker,
    EnrichExistingWorker,
    SyncWorker,
)

_MODE_CYCLE = (DESKTOP_MODE_DESKTOP, DESKTOP_MODE_NORMAL, DESKTOP_MODE_TOP)
_MODE_LABELS = {DESKTOP_MODE_DESKTOP: "📌 贴壁", DESKTOP_MODE_NORMAL: "🪟 常规", DESKTOP_MODE_TOP: "⬆️ 置顶"}
_RESIZE_MARGIN = 10


class PaperPulseWidget(MainWidgetUIMixin, QWidget):
    def __init__(self, storage: PaperStorage | None = None, *, auto_sync: bool = True) -> None:
        super().__init__()
        self.storage = storage or PaperStorage()
        self.settings = self.storage.load_settings()
        self.settings.autostart = is_autostart_enabled()
        self.topics = self.storage.load_topics()

        self._active_topic_id = "all"
        self._active_sources: set[str] = set()
        self._selected_paper_id = ""
        self._adhoc_query = ""
        self._adhoc_papers: list[Paper] | None = None
        self._visible_papers: dict[str, Paper] = {}
        self._cards: dict[str, PaperCard] = {}
        self._drag_offset: QPoint | None = None
        self._resize_edges: Qt.Edge = Qt.Edge(0)
        self._resize_origin_global: QPoint | None = None
        self._resize_origin_geo: QRect | None = None
        self._dialog_open = False
        self._quitting = False
        self._sync_worker: SyncWorker | None = None
        self._sync_in_progress = False
        self._pending_resync = False
        self._search_worker: AdHocSearchWorker | None = None
        self._ai_worker: AISummaryWorker | None = None
        self._abs_translate_worker: AbstractTranslateWorker | None = None
        self._pending_abs_translate_id: str = ""
        self._enrich_worker: EnrichExistingWorker | None = None
        self._update_worker: UpdateCheckWorker | None = None
        self._available_release: ReleaseInfo | None = None
        self._preview_theme: str | None = None

        self.app_icon = build_app_icon(64)
        self.setWindowTitle("PaperPulse")
        self.setWindowIcon(self.app_icon)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setMouseTracking(True)
        self.setMinimumSize(415, 480)

        self._build_ui()
        self.shell.setMouseTracking(True)
        self.shell.installEventFilter(self)
        self.detail_win = PaperDetailWindow()
        self.dock = EdgeDockController(self, can_auto_hide=self._can_auto_hide, parent=self)
        self.tray = TrayController(self.app_icon, self)
        self.sync_timer = QTimer(self)
        self.sync_timer.timeout.connect(self.trigger_sync)
        self._save_geo_timer = QTimer(self)
        self._save_geo_timer.setSingleShot(True)
        self._save_geo_timer.setInterval(260)
        self._save_geo_timer.timeout.connect(self._save_geometry)

        self._connect_signals()
        self._apply_theme_and_window_mode(initial=True)
        self._restore_geometry()
        self._rebuild_topic_pills()
        self._reload_feed()
        self._reset_sync_timer()
        if auto_sync:
            QTimer.singleShot(500, self._trigger_backfill_enrichment)
            QTimer.singleShot(1100, self.trigger_sync)
            QTimer.singleShot(4500, lambda: self.check_for_updates(silent=True))

    def _connect_signals(self) -> None:
        self.mode_btn.clicked.connect(self._cycle_desktop_mode)
        self.autohide_btn.toggled.connect(self._toggle_edge_auto_hide)
        self.refresh_btn.clicked.connect(self.trigger_sync)
        self.settings_btn.clicked.connect(lambda: self.open_settings(0))
        self.add_topic_btn.clicked.connect(lambda: self.open_settings(0))
        self.hide_btn.clicked.connect(self.hide_to_tray)

        self.search_input.textChanged.connect(lambda _: self._reload_feed() if self._adhoc_papers is None else None)
        self.search_input.returnPressed.connect(self._trigger_live_search)
        self.live_search_btn.clicked.connect(self._trigger_live_search)
        self.subscribe_query_btn.clicked.connect(self._subscribe_current_adhoc)
        self.exit_search_btn.clicked.connect(self._exit_adhoc_mode)
        self.view_update_btn.clicked.connect(self._open_update_dialog)
        self.dismiss_update_btn.clicked.connect(lambda: self.update_banner.setVisible(False))

        for src, btn in self.source_buttons.items():
            btn.clicked.connect(lambda _=False, s=src: self._select_source(s))
        self.unread_only_btn.toggled.connect(lambda _: self._reload_feed())
        self.top_journal_btn.toggled.connect(lambda _: self._reload_feed())
        self.sort_combo.currentIndexChanged.connect(lambda _: self._reload_feed())
        self.mark_all_read_btn.clicked.connect(self._mark_all_read)
        self.export_bib_btn.clicked.connect(lambda: self.export_bibtex(starred_only=(self._active_topic_id == "starred")))

        self.detail_win.star_toggled.connect(self._on_star_toggled)
        self.detail_win.read_toggled.connect(self._on_read_toggled)
        self.detail_win.ai_summary_requested.connect(self._on_ai_summary_requested)
        self.detail_win.abstract_translate_requested.connect(self._on_abstract_translate_requested)
        self.detail_win.open_ai_settings_requested.connect(lambda: self.open_settings(2))

        self.tray.toggle_visibility_requested.connect(self.toggle_visibility)
        self.tray.refresh_requested.connect(self.trigger_sync)
        self.tray.mode_selected.connect(self._set_desktop_mode)
        self.tray.auto_hide_toggled.connect(self._toggle_edge_auto_hide)
        self.tray.autostart_toggled.connect(self._toggle_autostart)
        self.tray.settings_requested.connect(lambda: self.open_settings(0))
        self.tray.export_bibtex_requested.connect(lambda: self.export_bibtex(starred_only=True))
        self.tray.reset_geometry_requested.connect(self.reset_window_geometry)
        self.tray.check_update_requested.connect(lambda: self.check_for_updates(silent=False))
        self.tray.quit_requested.connect(self.quit_app)

    # ------------------------------------------------------------------ Styling & Window Mode
    def _apply_theme_and_window_mode(self, *, initial: bool = False) -> None:
        self._preview_theme = None
        qss = build_stylesheet(self.settings.theme)
        self.setStyleSheet(qss)
        self.detail_win.setStyleSheet(qss)
        self.detail_win.set_theme(self.settings.theme)
        self.setWindowOpacity(self.settings.opacity)
        self.detail_win.setWindowOpacity(min(1.0, self.settings.opacity + 0.04))

        mode = self.settings.desktop_mode
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if mode == DESKTOP_MODE_TOP:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        elif mode == DESKTOP_MODE_DESKTOP:
            flags |= Qt.WindowType.WindowStaysOnBottomHint

        was_visible = self.isVisible()
        self.setWindowFlags(flags)
        if was_visible and not initial:
            self.show()
        if mode == DESKTOP_MODE_DESKTOP:
            QTimer.singleShot(40, lambda: send_window_to_bottom(int(self.winId())))

        self.mode_btn.setText(_MODE_LABELS.get(mode, "🪟 常规"))
        self.autohide_btn.blockSignals(True)
        self.autohide_btn.setChecked(self.settings.edge_auto_hide)
        self.autohide_btn.blockSignals(False)
        self._sync_tray_state()

    def _restore_geometry(self) -> None:
        avail = (self.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        max_w = max(self.minimumWidth(), avail.width() - 12)
        max_h = max(self.minimumHeight(), avail.height() - 12)
        w = max(self.minimumWidth(), min(self.settings.window_w, max_w))
        h = max(self.minimumHeight(), min(self.settings.window_h, max_h))
        self.resize(w, h)
        if self.settings.window_x >= avail.left() - 40 and self.settings.window_y >= avail.top() - 20:
            x = max(avail.left(), min(self.settings.window_x, avail.right() - w + 1))
            y = max(avail.top(), min(self.settings.window_y, avail.bottom() - h + 1))
            self.move(x, y)
        else:
            self.move(avail.right() - w - 16, avail.top() + 32)
        self.dock.snap_to_screen_edge(snap_enabled=self.settings.edge_snap)
        if (w, h) != (self.settings.window_w, self.settings.window_h):
            self._save_geometry()

    def reset_window_geometry(self) -> None:
        avail = (self.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        w = min(450, max(self.minimumWidth(), avail.width() - 24))
        h = min(740, max(self.minimumHeight(), avail.height() - 40))
        self.show()
        self.dock.expand()
        self.resize(w, h)
        self.move(avail.right() - w - 18, avail.top() + 32)
        self.dock.snap_to_screen_edge(snap_enabled=self.settings.edge_snap)
        self._save_geometry()
        if self.settings.desktop_mode == DESKTOP_MODE_DESKTOP:
            send_window_to_bottom(int(self.winId()))
        else:
            self.raise_()
            self.activateWindow()

    def _save_geometry(self) -> None:
        if not self.dock.is_collapsed:
            self.settings.window_x, self.settings.window_y = self.x(), self.y()
            self.settings.window_w, self.settings.window_h = self.width(), self.height()
            self.storage.save_settings(self.settings)

    def _can_auto_hide(self) -> bool:
        return (
            self.settings.edge_auto_hide
            and not self._dialog_open
            and not self.detail_win.isVisible()
            and not self.search_input.hasFocus()
        )

    def _cycle_desktop_mode(self) -> None:
        cur = self.settings.desktop_mode
        nxt = _MODE_CYCLE[(_MODE_CYCLE.index(cur) + 1) % len(_MODE_CYCLE)] if cur in _MODE_CYCLE else DESKTOP_MODE_NORMAL
        self._set_desktop_mode(nxt)

    def _set_desktop_mode(self, mode: str) -> None:
        self.settings.desktop_mode = mode
        self.storage.save_settings(self.settings)
        self._apply_theme_and_window_mode()

    def _toggle_edge_auto_hide(self, enabled: bool) -> None:
        self.settings.edge_auto_hide = bool(enabled)
        self.storage.save_settings(self.settings)
        if not enabled:
            self.dock.expand()
        self._sync_tray_state()
        self.autohide_btn.blockSignals(True)
        self.autohide_btn.setChecked(self.settings.edge_auto_hide)
        self.autohide_btn.blockSignals(False)

    def _toggle_autostart(self, enabled: bool) -> None:
        ok, msg = set_autostart(bool(enabled))
        self.settings.autostart = is_autostart_enabled()
        self.storage.save_settings(self.settings)
        self._sync_tray_state()
        self.status_lbl.setText(msg if ok else f"自启设置失败：{msg}")

    def _sync_tray_state(self) -> None:
        unread = self.storage.count_unread()
        self.unread_badge.setText(f"{unread} 未读")
        self.unread_badge.setVisible(unread > 0)
        self.tray.sync_state(
            desktop_mode=self.settings.desktop_mode,
            auto_hide=self.settings.edge_auto_hide,
            autostart=self.settings.autostart,
            unread_count=unread,
        )

    # ------------------------------------------------------------------ Feed & Filters
    def _rebuild_topic_pills(self) -> None:
        while self.topic_bar_layout.count():
            item = self.topic_bar_layout.takeAt(0)
            if item.widget():
                w = item.widget()
                w.hide()
                w.setParent(None)
                w.deleteLater()
        pills = [("all", "全部", ""), ("starred", "★ 收藏", "")]
        pills.extend((t.topic_id, t.name, t.color) for t in self.topics if t.enabled)
        valid_ids = {p[0] for p in pills}
        if self._active_topic_id not in valid_ids:
            self._active_topic_id = "all"
        for tid, label, color in pills:
            display = (f"● {label}" if color else label).replace("&", "&&")
            btn = QPushButton(display)
            btn.setObjectName("PillBtn")
            btn.setCheckable(True)
            btn.setChecked(tid == self._active_topic_id)
            btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            btn.clicked.connect(lambda _=False, topic_id=tid: self._select_topic(topic_id))
            self.topic_bar_layout.addWidget(btn)
        self.topic_bar_layout.addStretch(1)
        self.topic_scroll.horizontalScrollBar().setValue(0)

    def _select_topic(self, topic_id: str) -> None:
        self._active_topic_id = topic_id
        if self._adhoc_papers is not None:
            self._exit_adhoc_mode()
            return
        self._rebuild_topic_pills()
        self._reload_feed()

    def _select_source(self, source: str) -> None:
        all_concrete = {k for k in self.source_buttons if k != "all"}
        if source == "all":
            self._active_sources.clear()
        else:
            if source in self._active_sources:
                self._active_sources.remove(source)
            else:
                self._active_sources.add(source)
            if self._active_sources == all_concrete:
                self._active_sources.clear()

        is_all = not self._active_sources
        for key, btn in self.source_buttons.items():
            btn.setChecked(is_all if key == "all" else (key in self._active_sources))
        self._reload_feed()

    @staticmethod
    def _parse_if_float(val: str) -> float:
        try:
            return float(val) if val else -1.0
        except (TypeError, ValueError):
            return -1.0

    def _current_papers(self) -> list[Paper]:
        sort_by = str(self.sort_combo.currentData() or "date")
        top_only = self.top_journal_btn.isChecked()
        if self._adhoc_papers is not None:
            items = list(self._adhoc_papers)
            if self._active_sources:
                items = [p for p in items if any(s in self._active_sources for s in p.sources)]
            if top_only:
                items = [p for p in items if p.jcr_quartile.upper() == "Q1" or p.xr_rank == "1区"]
            if sort_by == "citations":
                items.sort(key=lambda p: (p.citation_count, p.published_date), reverse=True)
            elif sort_by == "impact_factor":
                items.sort(key=lambda p: (self._parse_if_float(p.impact_factor), p.published_date), reverse=True)
            else:
                items.sort(key=lambda p: (p.published_date, p.citation_count), reverse=True)
            return items
        return self.storage.list_papers(
            topic_id=None if self._active_topic_id in ("all", "starred") else self._active_topic_id,
            sources=self._active_sources or None,
            starred_only=(self._active_topic_id == "starred"),
            unread_only=self.unread_only_btn.isChecked(),
            top_journal_only=top_only,
            search_text=self.search_input.text(),
            sort_by=sort_by,
        )

    def _reload_feed(self) -> None:
        while self.cards_layout.count() > 1:
            item = self.cards_layout.takeAt(0)
            if item.widget():
                w = item.widget()
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self._cards.clear()
        self._visible_papers.clear()
        papers = self._current_papers()
        if not papers:
            if self._sync_in_progress:
                empty_text = "⏳ 正在后台检索最新文献并匹配中文标题与分区...\n抓取完成后将自动显示，请稍候（约 5–15 秒）"
            else:
                empty_text = "暂无匹配文献\n点击右上角 ↻ 刷新，或在上方输入关键词按「全网搜」"
            empty = QLabel(empty_text)
            empty.setObjectName("MutedLabel")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setContentsMargins(16, 48, 16, 48)
            self.cards_layout.insertWidget(0, empty)
        else:
            for paper in papers:
                self._visible_papers[paper.paper_id] = paper
                card = PaperCard(
                    paper,
                    selected=(paper.paper_id == self._selected_paper_id),
                    bilingual_titles=self.settings.bilingual_titles,
                    theme=(self._preview_theme or self.settings.theme),
                )
                card.clicked.connect(self._on_paper_clicked)
                card.star_toggled.connect(self._on_star_toggled)
                card.bibtex_requested.connect(self._copy_paper_bibtex)
                card.open_url_requested.connect(self._open_paper_url)
                card.open_pdf_requested.connect(self._open_paper_pdf)
                self._cards[paper.paper_id] = card
                self.cards_layout.insertWidget(self.cards_layout.count() - 1, card)
        self._sync_tray_state()
        if self._adhoc_papers is None and not self._sync_in_progress:
            last_sync = self.storage.get_meta("last_sync_at")
            suffix = f" · 更新于 {last_sync}" if last_sync else ""
            self.status_lbl.setText(f"显示 {len(papers)} / 共 {self.storage.count_total()} 篇{suffix}")

    # ------------------------------------------------------------------ Sync, Search, AI
    def _reset_sync_timer(self) -> None:
        self.sync_timer.start(max(5, self.settings.refresh_interval_minutes) * 60 * 1000)

    def trigger_sync(self) -> None:
        if self._sync_in_progress or (self._sync_worker and self._sync_worker.isRunning()):
            self._pending_resync = True
            self.status_lbl.setText("⏳ 后台正在同步，完成后将自动抓取最新配置...")
            if not self._cards:
                self._reload_feed()
            return
        if not any(t.enabled for t in self.topics):
            self.status_lbl.setText("暂无启用的订阅方向，请点击 ⚙ 添加")
            return
        self._pending_resync = False
        self._sync_in_progress = True
        self.refresh_btn.setEnabled(False)
        self.refresh_btn.setText("⏳")
        self.status_lbl.setText("⏳ 正在后台同步文献并匹配 IF / JCR / 新锐分区与中文标题...")
        if not self._cards:
            self._reload_feed()
        self._sync_worker = SyncWorker(
            self.storage,
            self.topics,
            self.settings.lookback_days,
            bilingual_titles=self.settings.bilingual_titles,
            easyscholar_key=self.settings.easyscholar_key,
            parent=self,
        )
        self._sync_worker.finished_sync.connect(self._on_sync_finished)
        self._sync_worker.start()

    def _trigger_backfill_enrichment(self) -> None:
        if self._enrich_worker and self._enrich_worker.isRunning():
            return
        self._enrich_worker = EnrichExistingWorker(
            self.storage,
            bilingual_titles=self.settings.bilingual_titles,
            easyscholar_key=self.settings.easyscholar_key,
            parent=self,
        )
        self._enrich_worker.finished_enrich.connect(self._on_backfill_finished)
        self._enrich_worker.start()

    def _on_backfill_finished(self, updated: int) -> None:
        if updated > 0:
            self._reload_feed()

    def _on_sync_finished(self, new_count: int, total: int, errors: list[str]) -> None:
        self._sync_in_progress = False
        self.refresh_btn.setEnabled(True)
        self.refresh_btn.setText("↻")
        now_str = datetime.now().strftime("%H:%M")
        self.storage.set_meta("last_sync_at", now_str)
        self._reload_feed()
        msg = f"同步完成 ({now_str}) · 新增 {new_count} 篇 / 抓取 {total} 篇"
        cur_sort = str(self.sort_combo.currentData() or "date")
        if cur_sort == "citations":
            msg += " · 当前按高引排序"
        elif cur_sort == "impact_factor":
            msg += " · 当前按影响因子排序"
        if errors:
            msg += f" · {len(errors)} 个源提示"
            self.status_lbl.setToolTip("\n".join(errors))
        self.status_lbl.setText(msg)
        if new_count > 0 and self.settings.notify_new_papers:
            self.tray.notify("PaperPulse 发现最新文献", f"为你抓取到 {new_count} 篇新文献，点击托盘查看详情。")
        if self._pending_resync:
            self._pending_resync = False
            QTimer.singleShot(120, self.trigger_sync)

    def _trigger_live_search(self) -> None:
        query = self.search_input.text().strip()
        if not query or (self._search_worker and self._search_worker.isRunning()):
            return
        selected_kw = [s for s in KEYWORD_SOURCES if s in self._active_sources]
        sources = selected_kw if self._active_sources and selected_kw else list(KEYWORD_SOURCES)
        self.live_search_btn.setEnabled(False)
        self.status_lbl.setText(f"正在全网检索「{query[:26]}」并匹配分区与中文标题...")
        self._search_worker = AdHocSearchWorker(
            query,
            sources,
            lookback_days=self.settings.lookback_days,
            bilingual_titles=self.settings.bilingual_titles,
            easyscholar_key=self.settings.easyscholar_key,
            parent=self,
        )
        self._search_worker.finished_search.connect(self._on_live_search_finished)
        self._search_worker.start()

    def _on_live_search_finished(self, query: str, papers: list[Paper], errors: list[str]) -> None:
        self.live_search_btn.setEnabled(True)
        self._adhoc_query = query
        self._adhoc_papers = papers
        en_hint = ""
        if has_chinese(query):
            terms, ok = try_expand_search_queries_offline(query)
            if ok and terms:
                en_joined = ", ".join(terms)
                en_hint = f" → {en_joined[:32]}" + ("..." if len(en_joined) > 32 else "")
                self.search_banner_lbl.setToolTip(f"英文检索式：{en_joined}")
        else:
            self.search_banner_lbl.setToolTip("")
        self.search_banner_lbl.setText(f"全网即搜「{query[:20]}」{en_hint} · {len(papers)} 篇")
        self.search_banner.setVisible(True)
        self._reload_feed()
        self.status_lbl.setText(f"全网即搜完成：{len(papers)} 篇" + (f"（{len(errors)} 个源异常）" if errors else ""))

    def _subscribe_current_adhoc(self) -> None:
        q = self._adhoc_query.strip()
        if not q:
            return
        color = TOPIC_PALETTE[len(self.topics) % len(TOPIC_PALETTE)]
        if q.startswith(("http://", "https://")):
            venue_hint = self._adhoc_papers[0].venue if self._adhoc_papers else ""
            new_topic = TopicSubscription.create(
                name=(venue_hint or "RSS 订阅")[:18],
                query="",
                sources=[SOURCE_RSS],
                color=color,
                rss_urls=[q],
            )
        elif normalize_issn(q) and len(q) <= 10:
            norm_i = normalize_issn(q)
            venue_hint = self._adhoc_papers[0].venue if self._adhoc_papers else norm_i
            new_topic = TopicSubscription.create(
                name=venue_hint[:18],
                query="",
                sources=[SOURCE_CROSSREF],
                color=color,
                issns=[norm_i],
            )
        else:
            query_en = ""
            if has_chinese(q):
                terms, ok = try_expand_search_queries_offline(q)
                if ok and terms:
                    query_en = ", ".join(terms)
            new_topic = TopicSubscription.create(
                name=q[:18], query=q, query_en=query_en, sources=list(KEYWORD_SOURCES), color=color
            )
        self.topics.append(new_topic)
        self.storage.save_topics(self.topics)
        self._exit_adhoc_mode()
        self._active_topic_id = new_topic.topic_id
        self._rebuild_topic_pills()
        self.trigger_sync()

    def _exit_adhoc_mode(self) -> None:
        self._adhoc_query = ""
        self._adhoc_papers = None
        self.search_banner.setVisible(False)
        self.search_input.clear()
        self._rebuild_topic_pills()
        self._reload_feed()

    def _on_paper_clicked(self, paper_id: str) -> None:
        paper = self._visible_papers.get(paper_id) or self.storage.get_paper(paper_id)
        if not paper:
            return
        self._selected_paper_id = paper_id
        if self._adhoc_papers is None and not paper.is_read:
            self.storage.set_read(paper_id, True)
            paper.is_read = True
            paper.is_new = False
            self._reload_feed()
        else:
            for pid, card in self._cards.items():
                card.set_selected(pid == paper_id)
        self.detail_win.show_paper(paper, ai_configured=self.settings.ai.is_configured(), anchor_widget=self)

    def _on_star_toggled(self, paper_id: str, starred: bool) -> None:
        paper = self._visible_papers.get(paper_id)
        if self._adhoc_papers is not None and paper is not None:
            paper.is_starred = starred
            self.storage.upsert_papers([paper], reset_new_flags=False)
        self.storage.set_starred(paper_id, starred)
        self._reload_feed()

    def _on_read_toggled(self, paper_id: str, is_read: bool) -> None:
        if self._adhoc_papers is None:
            self.storage.set_read(paper_id, is_read)
            self._reload_feed()

    def _mark_all_read(self) -> None:
        self.storage.mark_all_read(None if self._active_topic_id in ("all", "starred") else self._active_topic_id)
        self._reload_feed()

    def _copy_paper_bibtex(self, paper_id: str) -> None:
        paper = self._visible_papers.get(paper_id) or self.storage.get_paper(paper_id)
        if paper:
            QGuiApplication.clipboard().setText(paper_to_bibtex(paper))
            self.status_lbl.setText("✓ 已复制 BibTeX 到剪贴板（可直接导入 Zotero）")

    def _open_paper_url(self, paper_id: str) -> None:
        paper = self._visible_papers.get(paper_id) or self.storage.get_paper(paper_id)
        if paper and paper.primary_link:
            QDesktopServices.openUrl(QUrl(paper.primary_link))

    def _open_paper_pdf(self, paper_id: str) -> None:
        paper = self._visible_papers.get(paper_id) or self.storage.get_paper(paper_id)
        if paper and paper.pdf_url:
            QDesktopServices.openUrl(QUrl(paper.pdf_url))

    def _on_ai_summary_requested(self, paper_id: str, _force: bool) -> None:
        paper = self._visible_papers.get(paper_id) or self.storage.get_paper(paper_id)
        if not paper:
            return
        if not self.settings.ai.is_configured():
            self.open_settings(2)
            return
        self.detail_win.set_ai_loading(paper_id)
        self._ai_worker = AISummaryWorker(
            self.storage, paper, self.settings.ai, persist=(self._adhoc_papers is None), parent=self
        )
        self._ai_worker.finished_ok.connect(self._on_ai_ok)
        self._ai_worker.finished_err.connect(self.detail_win.set_ai_error)
        self._ai_worker.start()

    def _on_ai_ok(self, paper_id: str, summary: str) -> None:
        fresh = self.storage.get_paper(paper_id)
        if paper_id in self._visible_papers:
            self._visible_papers[paper_id].ai_summary = summary
            if fresh and fresh.title_zh:
                self._visible_papers[paper_id].title_zh = fresh.title_zh
        self.detail_win.set_ai_result(paper_id, summary)
        if fresh and fresh.title_zh and self.detail_win.current_paper_id == paper_id:
            self.detail_win.title_zh_label.setText(fresh.title_zh)
            self.detail_win.title_zh_label.setVisible(True)
        self._reload_feed()

    def _on_abstract_translate_requested(self, paper_id: str) -> None:
        if self._quitting:
            return
        paper = self._visible_papers.get(paper_id) or self.storage.get_paper(paper_id)
        if not paper or not paper.abstract:
            return
        if paper.abstract_zh:
            self.detail_win.set_abstract_zh_result(paper_id, paper.abstract_zh)
            return
        if self._abs_translate_worker and self._abs_translate_worker.isRunning():
            self._pending_abs_translate_id = paper_id
            self.detail_win.set_abstract_translating(paper_id)
            return
        self._pending_abs_translate_id = ""
        self.detail_win.set_abstract_translating(paper_id)
        self._abs_translate_worker = AbstractTranslateWorker(
            self.storage,
            paper,
            persist=(self._adhoc_papers is None),
            parent=self,
        )
        self._abs_translate_worker.finished_ok.connect(self._on_abstract_translate_ok)
        self._abs_translate_worker.finished_err.connect(self._on_abstract_translate_err)
        self._abs_translate_worker.start()

    def _flush_pending_abstract_translate(self, finished_id: str) -> None:
        nxt = self._pending_abs_translate_id
        self._pending_abs_translate_id = ""
        if (
            nxt
            and nxt != finished_id
            and not self._quitting
            and self.detail_win.isVisible()
            and self.detail_win.current_paper_id == nxt
        ):
            QTimer.singleShot(40, lambda pid=nxt: self._on_abstract_translate_requested(pid))

    def _on_abstract_translate_ok(self, paper_id: str, abstract_zh: str) -> None:
        if paper_id in self._visible_papers:
            self._visible_papers[paper_id].abstract_zh = abstract_zh
        self.detail_win.set_abstract_zh_result(paper_id, abstract_zh)
        self._flush_pending_abstract_translate(paper_id)

    def _on_abstract_translate_err(self, paper_id: str, error_msg: str) -> None:
        self.detail_win.set_abstract_zh_error(paper_id, error_msg)
        self._flush_pending_abstract_translate(paper_id)

    def _show_message(
        self,
        icon: QMessageBox.Icon,
        title: str,
        text: str,
        buttons: QMessageBox.StandardButton = QMessageBox.StandardButton.Ok,
        default_button: QMessageBox.StandardButton = QMessageBox.StandardButton.NoButton,
    ) -> int:
        box = QMessageBox(self)
        box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        box.setIcon(icon)
        box.setWindowTitle(title)
        box.setText(text)
        box.setStandardButtons(buttons)
        if default_button != QMessageBox.StandardButton.NoButton:
            box.setDefaultButton(default_button)
        QTimer.singleShot(0, lambda b=box: (b.raise_(), b.activateWindow()))
        return box.exec()

    def export_bibtex(self, *, starred_only: bool = False) -> None:
        papers = self.storage.list_papers(starred_only=True, limit=500) if starred_only else self._current_papers()
        if not papers:
            self._show_message(QMessageBox.Icon.Information, "导出 BibTeX", "当前没有可导出的文献。")
            return
        self._dialog_open = True
        path, _ = QFileDialog.getSaveFileName(self, "导出 BibTeX (Zotero)", "paper_pulse_refs.bib", "BibTeX (*.bib)")
        self._dialog_open = False
        if path:
            Path(path).write_text(papers_to_bibtex(papers), encoding="utf-8")
            self.status_lbl.setText(f"✓ 已导出 {len(papers)} 篇文献到 {Path(path).name}")

    def _has_active_workers(self) -> bool:
        workers = (
            self._sync_worker,
            self._search_worker,
            self._ai_worker,
            self._abs_translate_worker,
            self._enrich_worker,
        )
        return any(w is not None and w.isRunning() for w in workers)

    def _migrate_data_dir(self, new_dir: str, load_existing: bool = False) -> tuple[bool, str]:
        if self._has_active_workers():
            return False, "当前正在后台同步或处理文献，请等待完成后再修改缓存目录。"
        ok, msg = self.storage.migrate_to_dir(new_dir, load_existing=load_existing)
        if ok:
            if load_existing:
                self.topics = self.storage.load_topics()
                self.settings = self.storage.load_settings()
                self.settings.autostart = is_autostart_enabled()
                self._rebuild_topic_pills()
            self._reload_feed()
            self.status_lbl.setText(f"✓ 缓存目录：{self.storage.db_path.parent}")
        return ok, msg

    def _on_theme_preview(self, theme_key: str) -> None:
        self._preview_theme = theme_key
        qss = build_stylesheet(theme_key)
        self.setStyleSheet(qss)
        self.detail_win.setStyleSheet(qss)
        self.detail_win.set_theme(theme_key)
        self._reload_feed()

    def _on_opacity_preview(self, opacity: float) -> None:
        clamped = max(0.4, min(1.0, float(opacity)))
        self.setWindowOpacity(clamped)
        self.detail_win.setWindowOpacity(min(1.0, clamped + 0.04))

    def open_settings(self, initial_tab: int = 0) -> None:
        self._dialog_open = True
        self.dock.expand()
        dlg = SettingsDialog(
            self.topics,
            self.settings,
            initial_tab=initial_tab,
            current_data_dir=str(self.storage.db_path.parent),
            migrate_data_dir_fn=self._migrate_data_dir,
            parent=self,
        )
        dlg.setStyleSheet(build_stylesheet(self.settings.theme))
        dlg.export_starred_bibtex_requested.connect(lambda: self.export_bibtex(starred_only=True))
        dlg.clear_cache_requested.connect(self._clear_cache)
        dlg.open_manual_requested.connect(self.open_user_manual)
        dlg.check_update_requested.connect(lambda: self.check_for_updates(silent=False))
        dlg.theme_preview_requested.connect(self._on_theme_preview)
        dlg.opacity_preview_requested.connect(self._on_opacity_preview)
        QTimer.singleShot(0, lambda d=dlg: (d.raise_(), d.activateWindow()))
        accepted = dlg.exec() == SettingsDialog.DialogCode.Accepted
        self._dialog_open = False
        if not accepted:
            if self._preview_theme is not None:
                self._preview_theme = None
                qss = build_stylesheet(self.settings.theme)
                self.setStyleSheet(qss)
                self.detail_win.setStyleSheet(qss)
                self.detail_win.set_theme(self.settings.theme)
                self._reload_feed()
            self.setWindowOpacity(self.settings.opacity)
            self.detail_win.setWindowOpacity(min(1.0, self.settings.opacity + 0.04))
            return
        old_bilingual = self.settings.bilingual_titles
        old_es_key = self.settings.easyscholar_key
        old_map = {
            t.topic_id: (
                t.query,
                t.query_en,
                t.exclude_terms,
                tuple(t.sources),
                t.enabled,
                tuple(t.issns),
                tuple(t.rss_urls),
            )
            for t in self.topics
        }
        auto_filled_en = dlg.initial_auto_en_map()
        self.topics = dlg.result_topics()
        self.settings = dlg.result_settings()
        self.storage.save_topics(self.topics)
        self.storage.save_settings(self.settings)
        set_autostart(self.settings.autostart)
        self.settings.autostart = is_autostart_enabled()
        self._apply_theme_and_window_mode()
        self.detail_win.set_ai_configured(self.settings.ai.is_configured())
        self._rebuild_topic_pills()
        self._reset_sync_timer()

        new_map = {
            t.topic_id: (
                t.query,
                t.query_en,
                t.exclude_terms,
                tuple(t.sources),
                t.enabled,
                tuple(t.issns),
                tuple(t.rss_urls),
            )
            for t in self.topics
        }

        def _effectively_same(tid: str) -> bool:
            if tid not in old_map or tid not in new_map:
                return False
            o, n = old_map[tid], new_map[tid]
            if o == n:
                return True
            # Legacy topic auto-filled with its own exact translation without user edits
            if (
                o[0] == n[0]
                and o[1] == ""
                and n[1] == auto_filled_en.get(tid, "")
                and o[2:] == n[2:]
            ):
                return True
            return False

        changed_ids = [tid for tid in old_map if not _effectively_same(tid)]
        added_ids = [tid for tid in new_map if tid not in old_map]
        if changed_ids:
            self.storage.purge_topic_unstarred_papers(changed_ids)
        self._reload_feed()
        if changed_ids or added_ids:
            self.trigger_sync()
        elif self.settings.bilingual_titles != old_bilingual or self.settings.easyscholar_key != old_es_key:
            self._trigger_backfill_enrichment()

    def _clear_cache(self) -> None:
        removed = self.storage.clear_unstarred_papers()
        self._reload_feed()
        self.status_lbl.setText(f"已清理 {removed} 条未收藏缓存")

    # ------------------------------------------------------------------ Auto Update
    def check_for_updates(self, *, silent: bool = False) -> None:
        if self._update_worker and self._update_worker.isRunning():
            return
        if not silent:
            self.status_lbl.setText("正在检查 GitHub 最新版本...")
        self._update_worker = UpdateCheckWorker(silent=silent, parent=self)
        self._update_worker.finished_check.connect(self._on_update_checked)
        self._update_worker.start()

    def _on_update_checked(self, release: object, err: str, silent: bool) -> None:
        info = release if isinstance(release, ReleaseInfo) else None
        if err:
            if not silent:
                self.status_lbl.setText("检查更新失败")
                ans = self._show_message(
                    QMessageBox.Icon.Warning,
                    "检查更新失败",
                    f"无法连接 GitHub 获取版本信息：\n{err}\n\n是否直接在浏览器打开 Releases 页面查看？",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if ans == QMessageBox.StandardButton.Yes:
                    QDesktopServices.openUrl(QUrl(RELEASES_PAGE_URL))
            return

        if info is None:
            if not silent:
                self.status_lbl.setText(f"✓ 当前已是最新版本 (v{__version__})")
                self._show_message(
                    QMessageBox.Icon.Information,
                    "检查更新",
                    f"当前已是最新版本（PaperPulse v{__version__}）。",
                )
            return

        self._available_release = info
        ignored = self.storage.get_meta("ignored_update_version")
        if silent and ignored == info.version:
            return

        self.update_banner_lbl.setText(f"🎉 发现新版本 {info.tag_name}")
        self.update_banner.setVisible(True)
        if not silent:
            self.status_lbl.setText(f"✓ 发现新版本 {info.tag_name}")
        if silent:
            if self.settings.notify_new_papers:
                self.tray.notify(
                    f"PaperPulse 发现新版本 {info.tag_name}",
                    "点击主面板顶部「立即更新」即可一键无损升级。",
                )
        else:
            self._open_update_dialog()

    def _open_update_dialog(self) -> None:
        if self._available_release is None:
            self.check_for_updates(silent=False)
            return
        self._dialog_open = True
        self.dock.expand()
        dlg = UpdateDialog(self._available_release, parent=self)
        dlg.setStyleSheet(build_stylesheet(self.settings.theme))
        dlg.ignore_version_requested.connect(self._ignore_update_version)
        dlg.quit_for_update_requested.connect(self.quit_app)
        QTimer.singleShot(0, lambda d=dlg: (d.raise_(), d.activateWindow()))
        dlg.exec()
        self._dialog_open = False

    def _ignore_update_version(self, version: str) -> None:
        self.storage.set_meta("ignored_update_version", version)
        self.update_banner.setVisible(False)

    # ------------------------------------------------------------------ Help & About
    def open_user_manual(self) -> None:
        app_dir = get_app_dir()
        for candidate in (
            app_dir / "docs" / "PaperPulse-Manual-CN.html",
            app_dir / "docs" / "PaperPulse使用说明书.html",
            app_dir / "PaperPulse-Manual-CN.html",
        ):
            if candidate.exists():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(candidate)))
                self.status_lbl.setText("✓ 已在浏览器打开离线图文使用说明书")
                return
        QDesktopServices.openUrl(QUrl(ONLINE_MANUAL_URL))
        self.status_lbl.setText("✓ 已在浏览器打开在线使用说明书")

    def open_about_dialog(self) -> None:
        self._dialog_open = True
        self.dock.expand()
        dlg = AboutDialog(self, theme=self.settings.theme)
        dlg.setStyleSheet(build_stylesheet(self.settings.theme))
        dlg.open_manual_requested.connect(self.open_user_manual)
        dlg.check_update_requested.connect(lambda: self.check_for_updates(silent=False))
        dlg.exec()
        self._dialog_open = False

    # ------------------------------------------------------------------ Window & Native Events
    def toggle_visibility(self) -> None:
        if self.isVisible() and not self.dock.is_collapsed:
            self.hide_to_tray()
        else:
            self.show()
            self.dock.expand()
            if self.settings.desktop_mode == DESKTOP_MODE_DESKTOP:
                send_window_to_bottom(int(self.winId()))
            else:
                self.raise_()
                self.activateWindow()

    def hide_to_tray(self) -> None:
        self.detail_win.hide()
        self.hide()

    def quit_app(self) -> None:
        self._quitting = True
        self._pending_abs_translate_id = ""
        self._save_geometry()
        self.detail_win.close()
        self.tray.hide()
        self.storage.close()
        QApplication.quit()

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self._quitting:
            event.ignore()
            self.hide_to_tray()
            return
        super().closeEvent(event)

    def enterEvent(self, event: QEvent) -> None:
        self.dock.on_mouse_enter()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        self.dock.on_mouse_leave()
        super().leaveEvent(event)

    def _hit_resize_edges(self, local_pos: QPoint) -> Qt.Edge:
        edges = Qt.Edge(0)
        if local_pos.x() <= _RESIZE_MARGIN:
            edges |= Qt.Edge.LeftEdge
        elif local_pos.x() >= self.width() - _RESIZE_MARGIN:
            edges |= Qt.Edge.RightEdge
        if local_pos.y() <= _RESIZE_MARGIN:
            edges |= Qt.Edge.TopEdge
        elif local_pos.y() >= self.height() - _RESIZE_MARGIN:
            edges |= Qt.Edge.BottomEdge
        return edges

    def _update_resize_cursor(self, edges: Qt.Edge) -> None:
        left = bool(edges & Qt.Edge.LeftEdge)
        right = bool(edges & Qt.Edge.RightEdge)
        top = bool(edges & Qt.Edge.TopEdge)
        bottom = bool(edges & Qt.Edge.BottomEdge)
        if (left and top) or (right and bottom):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif (right and top) or (left and bottom):
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        elif left or right:
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif top or bottom:
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        else:
            self.unsetCursor()

    def _begin_edge_resize(self, edges: Qt.Edge, global_pos: QPoint) -> None:
        self._resize_edges = edges
        self._resize_origin_global = global_pos
        self._resize_origin_geo = self.geometry()
        self._drag_offset = None
        self.dock.cancel_pending_hide()

    def _apply_edge_resize(self, global_pos: QPoint) -> None:
        if not self._resize_edges or self._resize_origin_global is None or self._resize_origin_geo is None:
            return
        delta = global_pos - self._resize_origin_global
        geo = QRect(self._resize_origin_geo)
        avail = (self.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        min_w, min_h = self.minimumWidth(), self.minimumHeight()
        max_w = max(min_w, avail.width() - 8)
        max_h = max(min_h, avail.height() - 8)

        if self._resize_edges & Qt.Edge.LeftEdge:
            new_left = min(geo.right() - min_w + 1, max(geo.right() - max_w + 1, geo.left() + delta.x()))
            geo.setLeft(new_left)
        elif self._resize_edges & Qt.Edge.RightEdge:
            new_w = max(min_w, min(max_w, geo.width() + delta.x()))
            geo.setWidth(new_w)

        if self._resize_edges & Qt.Edge.TopEdge:
            new_top = min(geo.bottom() - min_h + 1, max(avail.top(), geo.top() + delta.y()))
            if geo.bottom() - new_top + 1 > max_h:
                new_top = geo.bottom() - max_h + 1
            geo.setTop(new_top)
        elif self._resize_edges & Qt.Edge.BottomEdge:
            max_bottom = min(avail.bottom(), geo.top() + max_h - 1)
            new_bottom = max(geo.top() + min_h - 1, min(max_bottom, geo.bottom() + delta.y()))
            geo.setBottom(new_bottom)

        self.setGeometry(geo)

    def _finish_edge_resize(self) -> None:
        self._resize_edges = Qt.Edge(0)
        self._resize_origin_global = None
        self._resize_origin_geo = None
        self.unsetCursor()
        self.dock.snap_to_screen_edge(snap_enabled=self.settings.edge_snap)
        self._save_geometry()

    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.HoverMove and not self._resize_edges and self._drag_offset is None:
            pos = event.position().toPoint()  # type: ignore[attr-defined]
            self._update_resize_cursor(self._hit_resize_edges(pos))
        elif event.type() == QEvent.Type.HoverLeave and not self._resize_edges:
            self.unsetCursor()
        return super().event(event)

    def eventFilter(self, obj, event: QEvent) -> bool:
        if obj is self.shell:
            etype = event.type()
            if etype == QEvent.Type.MouseButtonPress and isinstance(event, QMouseEvent):
                if event.button() == Qt.MouseButton.LeftButton:
                    local_pos = self.mapFromGlobal(event.globalPosition().toPoint())
                    edges = self._hit_resize_edges(local_pos)
                    if edges:
                        self._begin_edge_resize(edges, event.globalPosition().toPoint())
                        return True
            elif etype == QEvent.Type.MouseMove and isinstance(event, QMouseEvent):
                if self._resize_edges and event.buttons() & Qt.MouseButton.LeftButton:
                    self._apply_edge_resize(event.globalPosition().toPoint())
                    return True
            elif etype == QEvent.Type.MouseButtonRelease and isinstance(event, QMouseEvent):
                if self._resize_edges:
                    self._finish_edge_resize()
                    return True
        return super().eventFilter(obj, event)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if not self._quitting and self.isVisible():
            self._save_geo_timer.start()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            edges = self._hit_resize_edges(event.position().toPoint())
            if edges:
                self._begin_edge_resize(edges, event.globalPosition().toPoint())
                event.accept()
                return
            if event.position().y() <= 46:
                self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                self.dock.cancel_pending_hide()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._resize_edges and event.buttons() & Qt.MouseButton.LeftButton:
            self._apply_edge_resize(event.globalPosition().toPoint())
            event.accept()
            return
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._resize_edges:
            self._finish_edge_resize()
            event.accept()
            return
        if self._drag_offset is not None:
            self._drag_offset = None
            self.dock.snap_to_screen_edge(snap_enabled=self.settings.edge_snap)
            self._save_geometry()
        super().mouseReleaseEvent(event)

    def nativeEvent(self, eventType, message):
        if self.settings.desktop_mode == DESKTOP_MODE_DESKTOP and eventType in (b"windows_generic_MSG", "windows_generic_MSG"):
            patch_windowposchanging_to_bottom(message)
        return super().nativeEvent(eventType, message)
