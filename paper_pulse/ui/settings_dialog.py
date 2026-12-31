from __future__ import annotations

import copy
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QMouseEvent
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import AUTHOR_URL, ISSUES_URL, REPO_URL, __app_name__, __author__, __version__
from ..ai_service import test_ai_connection
from ..candidates import CandidateTerm, fetch_online_candidates, get_offline_candidates
from ..journal_metrics import get_journal_metrics_service, parse_issns
from ..models import (
    AI_PROVIDER_PRESETS,
    AISettings,
    ALL_SOURCES,
    AppSettings,
    DESKTOP_MODE_DESKTOP,
    DESKTOP_MODE_NORMAL,
    DESKTOP_MODE_TOP,
    KEYWORD_SOURCES,
    SOURCE_ARXIV,
    SOURCE_CROSSREF,
    SOURCE_OPENALEX,
    SOURCE_PUBMED,
    SOURCE_RSS,
    TOPIC_PALETTE,
    TopicSubscription,
)
from ..storage import DB_FILENAME, default_data_dir
from ..translator import (
    clear_query_translation_cache,
    has_chinese,
    split_query_terms,
    translate_query_to_en_strict,
    try_expand_search_queries_offline,
)
from ..win_desktop import is_autostart_enabled
from .flow_layout import FlowLayout
from .issn_picker import JournalIssnPickerDialog
from .journal_presets import TopJournalPresetDialog
from .theme import (
    THEME_SPECS,
    build_app_icon,
    build_stylesheet,
    get_theme_palette,
    get_theme_spec,
)


class ThemePreviewCard(QFrame):
    """Clickable visual swatch card representing one curated PaperPulse theme."""

    clicked = Signal(str)

    def __init__(self, spec: dict, *, selected: bool = False, parent=None) -> None:
        super().__init__(parent)
        self.theme_key: str = str(spec["key"])
        self._name: str = str(spec["name"])
        self.setObjectName("ThemeCard")
        self.setProperty("selected", selected)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumWidth(96)
        self.setFixedHeight(86)

        root = QVBoxLayout(self)
        root.setContentsMargins(7, 7, 7, 6)
        root.setSpacing(4)

        # Miniature live window mockup
        mini = QFrame()
        mini.setFixedHeight(36)
        mini_border = "rgba(255,255,255,36)" if spec["is_dark"] else "rgba(15,23,42,26)"
        mini.setStyleSheet(
            f"background-color: {spec['preview_bg']}; "
            f"border: 1px solid {mini_border}; border-radius: 6px;"
        )
        mini_lay = QVBoxLayout(mini)
        mini_lay.setContentsMargins(5, 4, 5, 4)
        mini_lay.setSpacing(3)

        top_bar = QHBoxLayout()
        top_bar.setContentsMargins(0, 0, 0, 0)
        top_bar.setSpacing(3)
        pill = QFrame()
        pill.setFixedSize(18, 4)
        pill.setStyleSheet(f"background-color: {spec['preview_accent']}; border: none; border-radius: 2px;")
        top_bar.addWidget(pill)
        line = QFrame()
        line.setFixedSize(22, 3)
        line.setStyleSheet("background-color: rgba(148,163,184,95); border: none; border-radius: 1px;")
        top_bar.addWidget(line)
        top_bar.addStretch(1)
        mini_lay.addLayout(top_bar)

        card1 = QFrame()
        card1.setFixedHeight(8)
        card1.setStyleSheet(
            f"background-color: {spec['preview_card']}; "
            f"border: none; border-left: 2.5px solid {spec['preview_accent']}; border-radius: 2px;"
        )
        mini_lay.addWidget(card1)

        card2 = QFrame()
        card2.setFixedHeight(6)
        card2.setStyleSheet(
            f"background-color: {spec['preview_card']}; border: none; border-radius: 2px;"
        )
        mini_lay.addWidget(card2)
        root.addWidget(mini)

        self.name_lbl = QLabel()
        self.name_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.name_lbl.setStyleSheet("font-size: 11.5px; font-weight: 700;")
        root.addWidget(self.name_lbl)

        sub_lbl = QLabel(str(spec["subtitle"]))
        sub_lbl.setObjectName("MutedLabel")
        sub_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub_lbl.setStyleSheet("font-size: 10px;")
        root.addWidget(sub_lbl)

        self.set_selected(selected)

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", selected)
        self.name_lbl.setText(f"✓ {self._name}" if selected else self._name)
        self.style().unpolish(self)
        self.style().polish(self)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.theme_key)
        super().mouseReleaseEvent(event)


class AITestWorker(QThread):
    finished_ok = Signal(str)
    finished_err = Signal(str)

    def __init__(self, ai_settings: AISettings, parent=None) -> None:
        super().__init__(parent)
        self._ai_settings = ai_settings

    def run(self) -> None:
        try:
            reply = test_ai_connection(self._ai_settings)
            self.finished_ok.emit(reply)
        except Exception as exc:  # noqa: BLE001
            self.finished_err.emit(str(exc))


_DETACHED_WORKERS: set[QThread] = set()


class QueryTranslateWorker(QThread):
    finished_en = Signal(int, str, str, bool)  # seq, topic_id, translated_en, ok

    def __init__(self, seq: int, topic_id: str, raw_query: str, parent=None) -> None:
        super().__init__(parent)
        self._seq = seq
        self._topic_id = topic_id
        self._raw_query = raw_query

    def run(self) -> None:
        try:
            joined, ok = translate_query_to_en_strict(self._raw_query)
        except Exception:  # noqa: BLE001
            joined, ok = "", False
        self.finished_en.emit(self._seq, self._topic_id, joined, ok)


class CandidateLookupWorker(QThread):
    finished_candidates = Signal(int, str, object, object)  # seq, topic_id, list[CandidateTerm], list[str]

    def __init__(
        self,
        seq: int,
        topic_id: str,
        raw_query: str,
        query_en: str,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._seq = seq
        self._topic_id = topic_id
        self._raw_query = raw_query
        self._query_en = query_en

    def run(self) -> None:
        try:
            items, sources = fetch_online_candidates(self._raw_query, self._query_en, timeout=6.0)
        except Exception:  # noqa: BLE001
            items, sources = get_offline_candidates(self._raw_query, self._query_en), []
        self.finished_candidates.emit(self._seq, self._topic_id, items, sources)


class SettingsDialog(QDialog):
    export_starred_bibtex_requested = Signal()
    clear_cache_requested = Signal()
    open_manual_requested = Signal()
    check_update_requested = Signal()
    theme_preview_requested = Signal(str)
    opacity_preview_requested = Signal(float)

    def __init__(
        self,
        topics: list[TopicSubscription],
        settings: AppSettings,
        *,
        initial_tab: int = 0,
        current_data_dir: str = "",
        migrate_data_dir_fn: Callable[[str, bool], tuple[bool, str]] | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("SettingsDialog")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setWindowTitle("PaperPulse 设置与订阅管理")
        self.resize(780, 680)
        self.setMinimumSize(680, 560)

        self._topics: list[TopicSubscription] = copy.deepcopy(topics)
        self._settings: AppSettings = copy.deepcopy(settings)
        self._settings.autostart = is_autostart_enabled()
        self._selected_theme: str = get_theme_spec(self._settings.theme)["key"]
        self._theme_cards: dict[str, ThemePreviewCard] = {}
        self._current_data_dir: str = str(Path(current_data_dir).resolve()) if current_data_dir else str(default_data_dir())
        self._migrate_data_dir_fn = migrate_data_dir_fn
        self._loading_topic_form = False
        self._test_worker: AITestWorker | None = None
        self._translate_workers: list[QueryTranslateWorker] = []
        self._translate_seq = 0
        self._candidate_workers: list[CandidateLookupWorker] = []
        self._candidate_seq = 0
        self._candidate_terms: list[CandidateTerm] = []
        self._candidate_chips: list[tuple[str, QPushButton]] = []
        self._initial_auto_en: dict[str, str] = {}
        self._translate_timer = QTimer(self)
        self._translate_timer.setSingleShot(True)
        self._translate_timer.setInterval(480)
        self._translate_timer.timeout.connect(self._run_debounced_query_translation)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(14, 14, 14, 14)
        main_layout.setSpacing(12)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_topics_tab(), "📚 方向订阅")
        self.tabs.addTab(self._build_desktop_tab(), "🖥️ 桌面与刷新")
        self.tabs.addTab(self._build_ai_tab(), "✨ AI 摘要")
        self.tabs.addTab(self._build_help_tab(), "❓ 帮助与关于")
        self.tabs.setCurrentIndex(max(0, min(3, initial_tab)))
        main_layout.addWidget(self.tabs, 1)

        # Dialog buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch(1)

        cancel_btn = QPushButton("取消")
        cancel_btn.setObjectName("SecondaryBtn")
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)

        save_btn = QPushButton("保存并应用")
        save_btn.setObjectName("PrimaryBtn")
        save_btn.clicked.connect(self._on_save)
        btn_row.addWidget(save_btn)
        main_layout.addLayout(btn_row)

        self._refresh_topic_list(select_row=0 if self._topics else -1)

    # ------------------------------------------------------------------ Tab 1
    def _build_topics_tab(self) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(12)

        # Left column: topic list + actions
        left_col = QVBoxLayout()
        left_col.setSpacing(8)

        left_col.addWidget(QLabel("已订阅的研究方向"))
        self.topic_list = QListWidget()
        self.topic_list.setMinimumWidth(175)
        self.topic_list.currentRowChanged.connect(self._on_topic_selected)
        left_col.addWidget(self.topic_list, 1)

        list_btns = QHBoxLayout()
        list_btns.setSpacing(5)
        add_btn = QPushButton("＋ 新增")
        add_btn.setObjectName("PrimaryBtn")
        add_btn.setStyleSheet("padding: 5px 9px;")
        add_btn.clicked.connect(self._add_topic)
        list_btns.addWidget(add_btn)

        del_btn = QPushButton("删除")
        del_btn.setObjectName("SecondaryBtn")
        del_btn.setStyleSheet("padding: 4px 8px;")
        del_btn.clicked.connect(self._delete_topic)
        list_btns.addWidget(del_btn)

        up_btn = QPushButton("↑")
        up_btn.setObjectName("SecondaryBtn")
        up_btn.setFixedWidth(28)
        up_btn.setStyleSheet("padding: 4px 0px;")
        up_btn.setToolTip("上移")
        up_btn.clicked.connect(lambda: self._move_topic(-1))
        list_btns.addWidget(up_btn)

        down_btn = QPushButton("↓")
        down_btn.setObjectName("SecondaryBtn")
        down_btn.setFixedWidth(28)
        down_btn.setStyleSheet("padding: 4px 0px;")
        down_btn.setToolTip("下移")
        down_btn.clicked.connect(lambda: self._move_topic(1))
        list_btns.addWidget(down_btn)
        left_col.addLayout(list_btns)

        layout.addLayout(left_col, 3)

        # Right column: topic editor form inside a borderless scroll area (DPI-safe)
        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        right_panel = QWidget()
        right_panel.setMinimumWidth(0)
        right_col = QVBoxLayout(right_panel)
        right_col.setContentsMargins(2, 0, 10, 4)
        right_col.setSpacing(8)
        detail_hdr = QLabel("方向配置详情")
        detail_hdr.setObjectName("SectionTitle")
        right_col.addWidget(detail_hdr)

        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        form.setSpacing(9)

        self.topic_name_edit = QLineEdit()
        self.topic_name_edit.setPlaceholderText("例如：光声/超声影像 AI")
        self.topic_name_edit.textChanged.connect(self._sync_topic_from_form)
        form.addRow("显示名称：", self.topic_name_edit)

        self.topic_query_edit = QLineEdit()
        self.topic_query_edit.setPlaceholderText("支持中英文，多个并列方向用「、」或「,」隔开（纯追刊/RSS可留空）")
        self.topic_query_edit.textChanged.connect(self._sync_topic_from_form)
        self.topic_query_edit.textEdited.connect(self._on_query_text_edited)
        form.addRow("检索关键词：", self.topic_query_edit)

        query_en_row = QHBoxLayout()
        query_en_row.setSpacing(6)
        self.topic_query_en_edit = QLineEdit()
        self.topic_query_en_edit.setPlaceholderText("输入中文后自动译为英文检索式，可直接编辑微调（逗号分隔多个方向）")
        self.topic_query_en_edit.textChanged.connect(self._sync_topic_from_form)
        self.topic_query_en_edit.textEdited.connect(self._on_query_en_edited)
        query_en_row.addWidget(self.topic_query_en_edit, 1)

        self.retranslate_query_btn = QPushButton("🔄 重译")
        self.retranslate_query_btn.setObjectName("SecondaryBtn")
        self.retranslate_query_btn.setToolTip("按上方中文关键词重新自动翻译为英文检索式")
        self.retranslate_query_btn.clicked.connect(self._retranslate_current_query)
        query_en_row.addWidget(self.retranslate_query_btn)
        form.addRow("英文检索式：", query_en_row)

        q_hint = QLabel("中文会自动译为英文检索式，可直接修改补充（如加缩写 TLS, mIHC）；空格 = AND，顿号「、」或逗号「,」= OR。")
        q_hint.setObjectName("MutedLabel")
        q_hint.setWordWrap(True)
        q_hint.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        q_hint.setMinimumWidth(0)
        form.addRow("", q_hint)

        # English Candidate Terms recommendation box (offline + online Wikidata/OpenAlex)
        self.candidate_box = QFrame()
        self.candidate_box.setObjectName("CandidateBox")
        self.candidate_box.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self.candidate_box.setMinimumWidth(0)
        cand_lay = QVBoxLayout(self.candidate_box)
        cand_lay.setContentsMargins(10, 8, 10, 10)
        cand_lay.setSpacing(6)

        cand_hdr = QHBoxLayout()
        cand_hdr.setContentsMargins(0, 0, 0, 0)
        cand_hdr.setSpacing(8)
        cand_title = QLabel("英文候选词")
        cand_title.setStyleSheet("font-size: 12px; font-weight: 700;")
        cand_hdr.addWidget(cand_title)
        cand_hdr.addStretch(1)

        self.online_candidates_btn = QPushButton("🌐 联网补查")
        self.online_candidates_btn.setObjectName("SecondaryBtn")
        self.online_candidates_btn.setStyleSheet("padding: 3px 9px; font-size: 11.5px;")
        self.online_candidates_btn.setToolTip("在线检索 Wikidata 官方英文别名与 OpenAlex 学术相关词")
        self.online_candidates_btn.clicked.connect(self._trigger_online_candidates)
        cand_hdr.addWidget(self.online_candidates_btn)
        cand_lay.addLayout(cand_hdr)

        self.candidate_status_lbl = QLabel("输入关键词后显示，勾选自动加入英文检索式")
        self.candidate_status_lbl.setObjectName("MutedLabel")
        self.candidate_status_lbl.setWordWrap(True)
        self.candidate_status_lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self.candidate_status_lbl.setMinimumWidth(0)
        cand_lay.addWidget(self.candidate_status_lbl)

        self.candidate_chips_host = QWidget()
        self.candidate_chips_host.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self.candidate_chips_host.setMinimumWidth(0)
        self.candidate_chips_layout = FlowLayout(self.candidate_chips_host, margin=0, h_spacing=6, v_spacing=6)
        cand_lay.addWidget(self.candidate_chips_host)
        form.addRow("", self.candidate_box)

        self.topic_exclude_edit = QLineEdit()
        self.topic_exclude_edit.setPlaceholderText("可选，屏蔽无关领域词（支持中英文，逗号/顿号分隔，如：parallel, encryption, 并行计算）")
        self.topic_exclude_edit.textChanged.connect(self._sync_topic_from_form)
        form.addRow("排除关键词：", self.topic_exclude_edit)

        sources_col = QVBoxLayout()
        sources_col.setSpacing(4)
        sources_r1 = QHBoxLayout()
        sources_r1.setSpacing(10)
        self.src_arxiv_cb = QCheckBox("arXiv")
        self.src_openalex_cb = QCheckBox("OpenAlex")
        self.src_pubmed_cb = QCheckBox("PubMed")
        for cb in (self.src_arxiv_cb, self.src_openalex_cb, self.src_pubmed_cb):
            cb.stateChanged.connect(self._sync_topic_from_form)
            sources_r1.addWidget(cb)
        sources_r1.addStretch(1)

        sources_r2 = QHBoxLayout()
        sources_r2.setSpacing(10)
        self.src_crossref_cb = QCheckBox("Crossref（支持期刊 ISSN）")
        self.src_rss_cb = QCheckBox("通用 RSS")
        for cb in (self.src_crossref_cb, self.src_rss_cb):
            cb.stateChanged.connect(self._sync_topic_from_form)
            sources_r2.addWidget(cb)
        sources_r2.addStretch(1)
        sources_col.addLayout(sources_r1)
        sources_col.addLayout(sources_r2)
        form.addRow("数据源：", sources_col)

        issn_row = QHBoxLayout()
        issn_row.setSpacing(6)
        self.topic_issns_edit = QLineEdit()
        self.topic_issns_edit.setPlaceholderText("可选，逗号分隔，如：0278-0062, 1361-8415")
        self.topic_issns_edit.textChanged.connect(self._sync_topic_from_form)
        issn_row.addWidget(self.topic_issns_edit, 1)

        self.pick_issn_btn = QPushButton("🔍 查期刊ISSN")
        self.pick_issn_btn.setObjectName("SecondaryBtn")
        self.pick_issn_btn.setToolTip("从内置 2.3 万刊离线库按期刊名搜索并填入 ISSN")
        self.pick_issn_btn.clicked.connect(self._open_issn_picker)
        issn_row.addWidget(self.pick_issn_btn)

        self.preset_btn = QPushButton("⭐ 顶刊预设")
        self.preset_btn.setObjectName("SecondaryBtn")
        self.preset_btn.setToolTip("一键添加 Nature / IEEE 直连 RSS 与 Optica / SPIE / Elsevier 期刊 ISSN")
        self.preset_btn.clicked.connect(self._open_top_journal_presets)
        issn_row.addWidget(self.preset_btn)
        form.addRow("追更期刊 ISSN：", issn_row)

        self.topic_rss_edit = QPlainTextEdit()
        self.topic_rss_edit.setPlaceholderText(
            "可选，每行一条 RSS / Atom 链接（支持 WoS / Springer / Nature / IEEE 等）\n"
            "例如：https://www.nature.com/nature.rss"
        )
        self.topic_rss_edit.setMaximumHeight(70)
        self.topic_rss_edit.textChanged.connect(self._sync_topic_from_form)
        form.addRow("RSS 订阅链接：", self.topic_rss_edit)

        max_row = QHBoxLayout()
        max_row.setSpacing(6)
        self.topic_max_dec_btn = QPushButton("−")
        self.topic_max_dec_btn.setObjectName("SecondaryBtn")
        self.topic_max_dec_btn.setFixedWidth(32)
        self.topic_max_dec_btn.setAutoRepeat(True)
        self.topic_max_dec_btn.setToolTip("减少单源抓取篇数")
        max_row.addWidget(self.topic_max_dec_btn)

        self.topic_max_spin = QSpinBox()
        self.topic_max_spin.setRange(3, 40)
        self.topic_max_spin.setSuffix(" 篇 / 源")
        self.topic_max_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.topic_max_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.topic_max_spin.valueChanged.connect(self._on_max_spin_changed)
        max_row.addWidget(self.topic_max_spin, 1)

        self.topic_max_inc_btn = QPushButton("＋")
        self.topic_max_inc_btn.setObjectName("SecondaryBtn")
        self.topic_max_inc_btn.setFixedWidth(32)
        self.topic_max_inc_btn.setAutoRepeat(True)
        self.topic_max_inc_btn.setToolTip("增加单源抓取篇数")
        max_row.addWidget(self.topic_max_inc_btn)

        self.topic_max_dec_btn.clicked.connect(self.topic_max_spin.stepDown)
        self.topic_max_inc_btn.clicked.connect(self.topic_max_spin.stepUp)
        form.addRow("单源抓取数：", max_row)

        self.topic_color_combo = QComboBox()
        color_names = [
            ("靛蓝 #5B8CFF", TOPIC_PALETTE[0]),
            ("翡翠 #2CC59B", TOPIC_PALETTE[1]),
            ("紫罗兰 #A67BFF", TOPIC_PALETTE[2]),
            ("琥珀 #F59E0B", TOPIC_PALETTE[3]),
            ("玫红 #EC4899", TOPIC_PALETTE[4]),
            ("青蓝 #06B6D4", TOPIC_PALETTE[5]),
        ]
        for label, hex_code in color_names:
            self.topic_color_combo.addItem(label, hex_code)
        self.topic_color_combo.currentIndexChanged.connect(self._sync_topic_from_form)
        form.addRow("标签颜色：", self.topic_color_combo)

        self.topic_enabled_cb = QCheckBox("启用该方向定时抓取")
        self.topic_enabled_cb.stateChanged.connect(self._sync_topic_from_form)
        form.addRow("状态：", self.topic_enabled_cb)

        right_col.addLayout(form)
        right_col.addStretch(1)
        right_scroll.setWidget(right_panel)
        layout.addWidget(right_scroll, 7)
        return page

    def _refresh_topic_list(self, select_row: int = -1) -> None:
        self._loading_topic_form = True
        self.topic_list.clear()
        for topic in self._topics:
            prefix = "● " if topic.enabled else "○ "
            item = QListWidgetItem(f"{prefix}{topic.name or '(未命名)'}")
            item.setToolTip(f"{topic.query}\n数据源: {', '.join(topic.sources)}")
            self.topic_list.addItem(item)
        self._loading_topic_form = False

        if 0 <= select_row < self.topic_list.count():
            self.topic_list.setCurrentRow(select_row)
        else:
            self._set_topic_editor_enabled(False)

    def _set_topic_editor_enabled(self, enabled: bool) -> None:
        for w in (
            self.topic_name_edit,
            self.topic_query_edit,
            self.topic_query_en_edit,
            self.retranslate_query_btn,
            self.candidate_box,
            self.online_candidates_btn,
            self.topic_exclude_edit,
            self.src_arxiv_cb,
            self.src_openalex_cb,
            self.src_pubmed_cb,
            self.src_crossref_cb,
            self.src_rss_cb,
            self.topic_issns_edit,
            self.pick_issn_btn,
            self.preset_btn,
            self.topic_rss_edit,
            self.topic_max_spin,
            self.topic_max_dec_btn,
            self.topic_max_inc_btn,
            self.topic_color_combo,
            self.topic_enabled_cb,
        ):
            w.setEnabled(enabled)
        if enabled:
            self._update_max_spin_buttons()

    def _on_max_spin_changed(self, _value: int) -> None:
        self._update_max_spin_buttons()
        self._sync_topic_from_form()

    def _update_max_spin_buttons(self) -> None:
        if not self.topic_max_spin.isEnabled():
            self.topic_max_dec_btn.setEnabled(False)
            self.topic_max_inc_btn.setEnabled(False)
            return
        val = self.topic_max_spin.value()
        self.topic_max_dec_btn.setEnabled(val > self.topic_max_spin.minimum())
        self.topic_max_inc_btn.setEnabled(val < self.topic_max_spin.maximum())

    def _on_topic_selected(self, row: int) -> None:
        self._translate_timer.stop()
        if row < 0 or row >= len(self._topics):
            self._set_topic_editor_enabled(False)
            return
        self._set_topic_editor_enabled(True)
        self._loading_topic_form = True
        topic = self._topics[row]
        self.topic_name_edit.setText(topic.name)
        self.topic_query_edit.setText(topic.query)
        self.topic_query_en_edit.setText(topic.query_en)
        self.topic_exclude_edit.setText(topic.exclude_terms)
        self.retranslate_query_btn.setEnabled(has_chinese(topic.query))
        self.src_arxiv_cb.setChecked(SOURCE_ARXIV in topic.sources)
        self.src_openalex_cb.setChecked(SOURCE_OPENALEX in topic.sources)
        self.src_pubmed_cb.setChecked(SOURCE_PUBMED in topic.sources)
        self.src_crossref_cb.setChecked(SOURCE_CROSSREF in topic.sources)
        self.src_rss_cb.setChecked(SOURCE_RSS in topic.sources)
        self.topic_issns_edit.setText(", ".join(topic.issns))
        self.topic_rss_edit.setPlainText("\n".join(topic.rss_urls))
        self.topic_max_spin.setValue(topic.max_results)
        self._update_max_spin_buttons()
        idx = self.topic_color_combo.findData(topic.color)
        self.topic_color_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.topic_enabled_cb.setChecked(topic.enabled)
        self._loading_topic_form = False

        if has_chinese(topic.query) and (
            not topic.query_en.strip() or has_chinese(topic.query_en)
        ):
            self._trigger_query_translation(topic.topic_id, topic.query, mark_initial_auto=True)
        self._refresh_offline_candidates()

    def _on_query_text_edited(self, text: str) -> None:
        row = self.topic_list.currentRow()
        if row < 0 or row >= len(self._topics):
            return
        topic = self._topics[row]
        self._initial_auto_en.pop(topic.topic_id, None)
        q = text.strip()
        self.retranslate_query_btn.setEnabled(has_chinese(q))
        self._translate_seq += 1

        if not q or not has_chinese(q):
            self._translate_timer.stop()
            self._set_query_en_programmatically(topic, "")
            self._refresh_offline_candidates()
            return

        terms, all_resolved = try_expand_search_queries_offline(q)
        if all_resolved:
            self._translate_timer.stop()
            self._set_query_en_programmatically(topic, ", ".join(terms))
        else:
            self._translate_timer.start()
        self._refresh_offline_candidates()

    def _on_query_en_edited(self, _text: str) -> None:
        self._translate_timer.stop()
        self._translate_seq += 1
        row = self.topic_list.currentRow()
        if 0 <= row < len(self._topics):
            self._initial_auto_en.pop(self._topics[row].topic_id, None)
        self._sync_candidate_chip_states()

    def _retranslate_current_query(self) -> None:
        row = self.topic_list.currentRow()
        if row < 0 or row >= len(self._topics):
            return
        topic = self._topics[row]
        q = self.topic_query_edit.text().strip()
        if not q or not has_chinese(q):
            return
        self._initial_auto_en.pop(topic.topic_id, None)
        clear_query_translation_cache(q)
        self._trigger_query_translation(topic.topic_id, q, mark_initial_auto=False)

    def _run_debounced_query_translation(self) -> None:
        row = self.topic_list.currentRow()
        if row < 0 or row >= len(self._topics):
            return
        topic = self._topics[row]
        q = self.topic_query_edit.text().strip()
        if q and has_chinese(q):
            self._trigger_query_translation(topic.topic_id, q, mark_initial_auto=False)

    def _set_query_en_programmatically(self, topic: TopicSubscription, value: str) -> None:
        topic.query_en = value.strip()
        row = self.topic_list.currentRow()
        if 0 <= row < len(self._topics) and self._topics[row].topic_id == topic.topic_id:
            self._loading_topic_form = True
            self.topic_query_en_edit.setText(topic.query_en)
            self._loading_topic_form = False
            self._sync_candidate_chip_states()

    def _trigger_query_translation(
        self, topic_id: str, raw_query: str, *, mark_initial_auto: bool
    ) -> None:
        terms, all_resolved = try_expand_search_queries_offline(raw_query)
        target_topic = next((t for t in self._topics if t.topic_id == topic_id), None)
        if target_topic is None:
            return
        if all_resolved:
            joined = ", ".join(terms)
            if mark_initial_auto:
                self._initial_auto_en[topic_id] = joined
            self._set_query_en_programmatically(target_topic, joined)
            return

        self._translate_seq += 1
        seq = self._translate_seq
        self.topic_query_en_edit.setPlaceholderText("正在自动译为英文检索式...")
        worker = QueryTranslateWorker(seq, topic_id, raw_query, parent=self)
        worker.finished_en.connect(
            lambda s, tid, en, ok, mia=mark_initial_auto: self._on_query_translated(s, tid, en, ok, mia)
        )
        worker.finished.connect(lambda w=worker: self._cleanup_translate_worker(w))
        self._translate_workers.append(worker)
        worker.start()

    def _on_query_translated(
        self, seq: int, topic_id: str, translated_en: str, ok: bool, mark_initial_auto: bool
    ) -> None:
        if seq != self._translate_seq:
            return
        if not ok or not translated_en or has_chinese(translated_en):
            self.topic_query_en_edit.setPlaceholderText(
                "自动翻译超时，请稍后点右侧「重译」或直接手动输入英文检索词"
            )
            return
        self.topic_query_en_edit.setPlaceholderText(
            "输入中文后自动译为英文检索式，可直接编辑微调（逗号分隔多个方向）"
        )
        target_topic = next((t for t in self._topics if t.topic_id == topic_id), None)
        if target_topic is None:
            return
        if mark_initial_auto:
            self._initial_auto_en[topic_id] = translated_en
        self._set_query_en_programmatically(target_topic, translated_en)
        self._refresh_offline_candidates()

    # ------------------------------------------------------------------ Candidate Terms
    def _active_english_terms(self) -> list[str]:
        en_text = self.topic_query_en_edit.text().strip()
        if en_text:
            return split_query_terms(en_text)
        raw = self.topic_query_edit.text().strip()
        if raw and not has_chinese(raw):
            return split_query_terms(raw)
        return []

    def _render_candidate_chips(
        self,
        candidates: list[CandidateTerm],
        *,
        status_text: str,
    ) -> None:
        self._candidate_terms = list(candidates)
        self._candidate_chips.clear()
        self.candidate_chips_layout.clear_widgets()
        self.candidate_status_lbl.setText(status_text)

        active_lower = {t.lower() for t in self._active_english_terms()}
        for cand in candidates:
            is_checked = cand.term.lower() in active_lower
            btn = QPushButton(f"✓  {cand.term}" if is_checked else f"＋  {cand.term}")
            btn.setObjectName("CandidateChip")
            btn.setCheckable(True)
            btn.setChecked(is_checked)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            tip = f"来源：{cand.source}"
            if cand.note:
                tip += f"\n{cand.note}"
            tip += "\n点击可加入或移出「英文检索式」"
            btn.setToolTip(tip)
            btn.clicked.connect(
                lambda checked=False, t=cand.term: self._on_candidate_chip_toggled(t, bool(checked))
            )
            self.candidate_chips_layout.addWidget(btn)
            self._candidate_chips.append((cand.term, btn))

        self.candidate_chips_host.setVisible(bool(candidates))
        self.candidate_chips_host.updateGeometry()

    def _sync_candidate_chip_states(self) -> None:
        active_lower = {t.lower() for t in self._active_english_terms()}
        for term, btn in self._candidate_chips:
            checked = term.lower() in active_lower
            btn.blockSignals(True)
            btn.setChecked(checked)
            btn.setText(f"✓  {term}" if checked else f"＋  {term}")
            btn.blockSignals(False)
            btn.adjustSize()
        self.candidate_chips_layout.invalidate()
        self.candidate_chips_host.updateGeometry()
        self.candidate_box.updateGeometry()

    def _on_candidate_chip_toggled(self, term: str, checked: bool) -> None:
        row = self.topic_list.currentRow()
        if row < 0 or row >= len(self._topics):
            return
        topic = self._topics[row]
        self._initial_auto_en.pop(topic.topic_id, None)
        current = self._active_english_terms()
        term_low = term.lower()

        if checked:
            if not any(t.lower() == term_low for t in current):
                current.append(term)
        else:
            current = [t for t in current if t.lower() != term_low]

        self._set_query_en_programmatically(topic, ", ".join(current))

    def _refresh_offline_candidates(self) -> None:
        self._candidate_seq += 1
        self.online_candidates_btn.setText("🌐 联网补查")
        raw = self.topic_query_edit.text().strip()
        en = self.topic_query_en_edit.text().strip()
        has_seed = bool(raw or en)
        self.online_candidates_btn.setEnabled(has_seed and self.topic_query_edit.isEnabled())

        if not has_seed:
            self._render_candidate_chips([], status_text="输入关键词后显示，勾选自动加入英文检索式")
            return

        offline = get_offline_candidates(raw, en, max_items=10)
        if offline:
            sources = list(dict.fromkeys(c.source for c in offline if c.source != "已选"))
            src_lbl = " + ".join(sources) if sources else "当前检索式"
            self._render_candidate_chips(
                offline,
                status_text=f"{src_lbl} · {len(offline)} 个候选，勾选加入检索式（可点右侧联网补查更多）",
            )
        else:
            self._render_candidate_chips(
                [],
                status_text="离线词库暂无更多同义词，点击右侧「🌐 联网补查」获取 Wikidata / OpenAlex 学术词",
            )

    def _trigger_online_candidates(self) -> None:
        row = self.topic_list.currentRow()
        if row < 0 or row >= len(self._topics):
            return
        topic = self._topics[row]
        raw = self.topic_query_edit.text().strip()
        en = self.topic_query_en_edit.text().strip()
        if not raw and not en:
            return

        self._candidate_seq += 1
        seq = self._candidate_seq
        self.online_candidates_btn.setEnabled(False)
        self.online_candidates_btn.setText("补查中...")
        self.candidate_status_lbl.setText("正在联网查询 Wikidata 别名与 OpenAlex 学术关键词...")

        worker = CandidateLookupWorker(seq, topic.topic_id, raw, en, parent=self)
        worker.finished_candidates.connect(self._on_online_candidates_ready)
        worker.finished.connect(lambda w=worker: self._cleanup_candidate_worker(w))
        self._candidate_workers.append(worker)
        worker.start()

    def _on_online_candidates_ready(
        self,
        seq: int,
        topic_id: str,
        items: object,
        sources: object,
    ) -> None:
        if seq != self._candidate_seq:
            return
        row = self.topic_list.currentRow()
        if row < 0 or row >= len(self._topics) or self._topics[row].topic_id != topic_id:
            return
        self.online_candidates_btn.setEnabled(True)
        self.online_candidates_btn.setText("🌐 联网补查")
        cand_list = list(items) if isinstance(items, list) else []
        src_list = list(sources) if isinstance(sources, list) else []
        if cand_list:
            src_lbl = " + ".join(src_list) if src_list else "候选库"
            self._render_candidate_chips(
                cand_list,
                status_text=f"{src_lbl} · {len(cand_list)} 个候选，请核对含义并勾选",
            )
        else:
            self._render_candidate_chips(
                [],
                status_text="暂未查到更多候选词，可精简关键词重试或直接手动输入英文检索式",
            )

    def _cleanup_candidate_worker(self, worker: CandidateLookupWorker) -> None:
        if worker in self._candidate_workers:
            self._candidate_workers.remove(worker)
        _DETACHED_WORKERS.discard(worker)
        worker.deleteLater()

    def _cleanup_translate_worker(self, worker: QueryTranslateWorker) -> None:
        if worker in self._translate_workers:
            self._translate_workers.remove(worker)
        _DETACHED_WORKERS.discard(worker)
        worker.deleteLater()

    def done(self, result: int) -> None:
        self._translate_timer.stop()
        self._translate_seq += 1
        self._candidate_seq += 1
        for worker in list(self._translate_workers):
            if worker.isRunning():
                worker.setParent(None)
                _DETACHED_WORKERS.add(worker)
                try:
                    worker.finished_en.disconnect()
                except (RuntimeError, TypeError):
                    pass
                worker.finished.connect(lambda w=worker: _DETACHED_WORKERS.discard(w))
        self._translate_workers.clear()
        for worker in list(self._candidate_workers):
            if worker.isRunning():
                worker.setParent(None)
                _DETACHED_WORKERS.add(worker)
                try:
                    worker.finished_candidates.disconnect()
                except (RuntimeError, TypeError):
                    pass
                worker.finished.connect(lambda w=worker: _DETACHED_WORKERS.discard(w))
        self._candidate_workers.clear()
        super().done(result)

    def initial_auto_en_map(self) -> dict[str, str]:
        return dict(self._initial_auto_en)

    def _open_issn_picker(self) -> None:
        picker = JournalIssnPickerDialog(self)
        picker.setStyleSheet(self.styleSheet())
        if picker.exec() != QDialog.DialogCode.Accepted:
            return
        picked = picker.selected_journal()
        if not picked or not picked.get("issn"):
            return
        existing = parse_issns(self.topic_issns_edit.text())
        if picked["issn"] not in existing:
            existing.append(picked["issn"])
        self.topic_issns_edit.setText(", ".join(existing))
        if not self.src_crossref_cb.isChecked():
            self.src_crossref_cb.setChecked(True)
        cur_name = self.topic_name_edit.text().strip()
        if not cur_name or cur_name.startswith("新方向"):
            self.topic_name_edit.setText(picked["name"][:24])

    def _open_top_journal_presets(self) -> None:
        dlg = TopJournalPresetDialog(self)
        dlg.setStyleSheet(self.styleSheet())
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        presets = dlg.selected_presets()
        if not presets:
            return

        issns = parse_issns(self.topic_issns_edit.text())
        rss_lines = [
            line.strip()
            for line in self.topic_rss_edit.toPlainText().splitlines()
            if line.strip()
        ]
        added_issn = False
        added_rss = False
        for p in presets:
            if p.mode == SOURCE_CROSSREF:
                if p.value not in issns:
                    issns.append(p.value)
                    added_issn = True
            elif p.mode == SOURCE_RSS:
                if p.value not in rss_lines:
                    rss_lines.append(p.value)
                    added_rss = True

        if added_issn:
            self.topic_issns_edit.setText(", ".join(issns))
            self.src_crossref_cb.setChecked(True)
        if added_rss:
            self.topic_rss_edit.setPlainText("\n".join(rss_lines))
            self.src_rss_cb.setChecked(True)

        cur_name = self.topic_name_edit.text().strip()
        if (not cur_name or cur_name.startswith("新方向")) and len(presets) == 1:
            self.topic_name_edit.setText(presets[0].title[:24])

    def _sync_topic_from_form(self) -> None:
        if self._loading_topic_form:
            return
        row = self.topic_list.currentRow()
        if row < 0 or row >= len(self._topics):
            return
        topic = self._topics[row]
        topic.name = self.topic_name_edit.text().strip() or "新研究方向"
        topic.query = self.topic_query_edit.text().strip()
        topic.query_en = self.topic_query_en_edit.text().strip()
        topic.exclude_terms = self.topic_exclude_edit.text().strip()
        topic.issns = parse_issns(self.topic_issns_edit.text())
        topic.rss_urls = [
            line.strip()
            for line in self.topic_rss_edit.toPlainText().splitlines()
            if line.strip().startswith(("http://", "https://"))
        ]
        # Auto-enable Crossref / RSS when user enters ISSNs or RSS links
        if topic.issns and not self.src_crossref_cb.isChecked():
            self.src_crossref_cb.blockSignals(True)
            self.src_crossref_cb.setChecked(True)
            self.src_crossref_cb.blockSignals(False)
        if topic.rss_urls and not self.src_rss_cb.isChecked():
            self.src_rss_cb.blockSignals(True)
            self.src_rss_cb.setChecked(True)
            self.src_rss_cb.blockSignals(False)

        selected_sources: list[str] = []
        for cb, code in (
            (self.src_arxiv_cb, SOURCE_ARXIV),
            (self.src_openalex_cb, SOURCE_OPENALEX),
            (self.src_pubmed_cb, SOURCE_PUBMED),
            (self.src_crossref_cb, SOURCE_CROSSREF),
            (self.src_rss_cb, SOURCE_RSS),
        ):
            if cb.isChecked():
                selected_sources.append(code)
        topic.sources = selected_sources or list(KEYWORD_SOURCES)
        topic.max_results = int(self.topic_max_spin.value())
        topic.color = str(self.topic_color_combo.currentData() or TOPIC_PALETTE[0])
        topic.enabled = self.topic_enabled_cb.isChecked()

        item = self.topic_list.item(row)
        if item is not None:
            prefix = "● " if topic.enabled else "○ "
            item.setText(f"{prefix}{topic.name}")

    def _add_topic(self) -> None:
        color = TOPIC_PALETTE[len(self._topics) % len(TOPIC_PALETTE)]
        new_topic = TopicSubscription.create(
            name=f"新方向 {len(self._topics) + 1}",
            query="",
            sources=list(KEYWORD_SOURCES),
            max_results=10,
            enabled=True,
            color=color,
        )
        self._topics.append(new_topic)
        self._refresh_topic_list(select_row=len(self._topics) - 1)
        self.topic_name_edit.setFocus()
        self.topic_name_edit.selectAll()

    def _delete_topic(self) -> None:
        row = self.topic_list.currentRow()
        if row < 0 or row >= len(self._topics):
            return
        self._topics.pop(row)
        next_row = min(row, len(self._topics) - 1)
        self._refresh_topic_list(select_row=next_row)

    def _move_topic(self, delta: int) -> None:
        row = self.topic_list.currentRow()
        target = row + delta
        if row < 0 or target < 0 or target >= len(self._topics):
            return
        self._topics[row], self._topics[target] = self._topics[target], self._topics[row]
        self._refresh_topic_list(select_row=target)

    # ------------------------------------------------------------------ Tab 2
    def _build_desktop_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 4, 8, 6)
        layout.setSpacing(10)

        # ---- Section 1: Appearance & Window ----
        sec_theme = QFrame()
        sec_theme.setObjectName("SettingsSection")
        st_lay = QVBoxLayout(sec_theme)
        st_lay.setContentsMargins(14, 11, 14, 12)
        st_lay.setSpacing(9)

        st_hdr = QHBoxLayout()
        st_title = QLabel("🎨 外观与窗口")
        st_title.setObjectName("SectionTitle")
        st_hdr.addWidget(st_title)
        st_hdr.addStretch(1)
        theme_hint = QLabel("点击卡片或拖动滑块实时预览，「取消」自动还原")
        theme_hint.setObjectName("MutedLabel")
        st_hdr.addWidget(theme_hint)
        st_lay.addLayout(st_hdr)

        # Dedicated fixed-height container so Qt never squashes theme cards at any DPI
        theme_strip = QWidget()
        theme_strip.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        theme_strip.setFixedHeight(90)
        theme_row = QHBoxLayout(theme_strip)
        theme_row.setContentsMargins(0, 0, 0, 0)
        theme_row.setSpacing(8)
        self._theme_cards.clear()
        for spec in THEME_SPECS:
            card = ThemePreviewCard(
                spec,
                selected=(spec["key"] == self._selected_theme),
            )
            card.clicked.connect(self._on_theme_card_clicked)
            self._theme_cards[spec["key"]] = card
            theme_row.addWidget(card, 1)
        st_lay.addWidget(theme_strip)

        win_row = QHBoxLayout()
        win_row.setSpacing(10)
        win_row.addWidget(QLabel("桌面层级："))
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("贴壁底层（不遮挡工作窗）", DESKTOP_MODE_DESKTOP)
        self.mode_combo.addItem("常规悬浮窗口", DESKTOP_MODE_NORMAL)
        self.mode_combo.addItem("始终置顶悬浮", DESKTOP_MODE_TOP)
        idx = self.mode_combo.findData(self._settings.desktop_mode)
        self.mode_combo.setCurrentIndex(idx if idx >= 0 else 1)
        win_row.addWidget(self.mode_combo, 3)

        win_row.addSpacing(8)
        win_row.addWidget(QLabel("不透明度："))
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(40, 100)
        self.opacity_slider.setValue(int(round(self._settings.opacity * 100)))
        self.opacity_val_lbl = QLabel(f"{self.opacity_slider.value()}%")
        self.opacity_val_lbl.setMinimumWidth(36)
        self.opacity_val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.opacity_slider.valueChanged.connect(self._on_opacity_changed)
        win_row.addWidget(self.opacity_slider, 2)
        win_row.addWidget(self.opacity_val_lbl)
        st_lay.addLayout(win_row)
        layout.addWidget(sec_theme)

        # ---- Section 2: Sync & Desktop Behavior ----
        sec_sync = QFrame()
        sec_sync.setObjectName("SettingsSection")
        ss_lay = QVBoxLayout(sec_sync)
        ss_lay.setContentsMargins(14, 11, 14, 12)
        ss_lay.setSpacing(9)

        ss_title = QLabel("🔄 刷新与桌面行为")
        ss_title.setObjectName("SectionTitle")
        ss_lay.addWidget(ss_title)

        freq_row = QHBoxLayout()
        freq_row.setSpacing(10)
        freq_row.addWidget(QLabel("自动刷新："))
        self.refresh_combo = QComboBox()
        for label, mins in (
            ("每 15 分钟", 15),
            ("每 30 分钟", 30),
            ("每 1 小时", 60),
            ("每 3 小时", 180),
            ("每 6 小时", 360),
            ("每 12 小时", 720),
            ("每天 (24 小时)", 1440),
        ):
            self.refresh_combo.addItem(label, mins)
        r_idx = self.refresh_combo.findData(self._settings.refresh_interval_minutes)
        self.refresh_combo.setCurrentIndex(r_idx if r_idx >= 0 else 2)
        freq_row.addWidget(self.refresh_combo, 1)

        freq_row.addSpacing(12)
        freq_row.addWidget(QLabel("文献范围："))
        self.lookback_combo = QComboBox()
        for label, days in (
            ("最近 30 天", 30),
            ("最近 90 天", 90),
            ("最近 180 天（半年）", 180),
            ("最近 365 天（一年）", 365),
        ):
            self.lookback_combo.addItem(label, days)
        l_idx = self.lookback_combo.findData(self._settings.lookback_days)
        self.lookback_combo.setCurrentIndex(l_idx if l_idx >= 0 else 2)
        freq_row.addWidget(self.lookback_combo, 1)
        ss_lay.addLayout(freq_row)

        cb_grid = QGridLayout()
        cb_grid.setContentsMargins(0, 2, 0, 0)
        cb_grid.setHorizontalSpacing(18)
        cb_grid.setVerticalSpacing(7)

        self.edge_snap_cb = QCheckBox("拖动到屏幕左/右/上边缘自动吸附")
        self.edge_snap_cb.setChecked(self._settings.edge_snap)
        cb_grid.addWidget(self.edge_snap_cb, 0, 0)

        self.edge_hide_cb = QCheckBox("停靠边缘移出自动收起（悬停滑出）")
        self.edge_hide_cb.setChecked(self._settings.edge_auto_hide)
        cb_grid.addWidget(self.edge_hide_cb, 0, 1)

        self.notify_cb = QCheckBox("发现新文献时右下角弹窗提醒")
        self.notify_cb.setChecked(self._settings.notify_new_papers)
        cb_grid.addWidget(self.notify_cb, 1, 0)

        self.autostart_cb = QCheckBox("Windows 开机自动启动（静默后台）")
        self.autostart_cb.setChecked(self._settings.autostart)
        cb_grid.addWidget(self.autostart_cb, 1, 1)

        self.bilingual_cb = QCheckBox("文献标题中英双语显示（免 Key 自动翻译并缓存到本地）")
        self.bilingual_cb.setChecked(self._settings.bilingual_titles)
        cb_grid.addWidget(self.bilingual_cb, 2, 0, 1, 2)
        ss_lay.addLayout(cb_grid)
        layout.addWidget(sec_sync)

        # ---- Section 3: Storage & Journal Metrics ----
        sec_data = QFrame()
        sec_data.setObjectName("SettingsSection")
        sd_lay = QVBoxLayout(sec_data)
        sd_lay.setContentsMargins(14, 11, 14, 12)
        sd_lay.setSpacing(8)

        sd_hdr = QHBoxLayout()
        sd_title = QLabel("💾 数据缓存与期刊库")
        sd_title.setObjectName("SectionTitle")
        sd_hdr.addWidget(sd_title)
        sd_hdr.addStretch(1)
        j_count = get_journal_metrics_service().count_journals()
        es_hint = QLabel(f"内置离线库已收录 {j_count:,} 本期刊（IF / JCR / 2026 新锐）")
        es_hint.setObjectName("MutedLabel")
        sd_hdr.addWidget(es_hint)
        sd_lay.addLayout(sd_hdr)

        data_form = QFormLayout()
        data_form.setContentsMargins(0, 0, 0, 0)
        data_form.setSpacing(8)

        cache_row = QHBoxLayout()
        cache_row.setSpacing(6)
        self.data_dir_edit = QLineEdit(self._current_data_dir)
        self.data_dir_edit.setReadOnly(True)
        self.data_dir_edit.setToolTip(self._current_data_dir)
        cache_row.addWidget(self.data_dir_edit, 1)

        self.open_data_dir_btn = QPushButton("📂 打开目录")
        self.open_data_dir_btn.setObjectName("SecondaryBtn")
        self.open_data_dir_btn.clicked.connect(self._open_data_dir)
        cache_row.addWidget(self.open_data_dir_btn)

        self.change_data_dir_btn = QPushButton("📁 修改目录")
        self.change_data_dir_btn.setObjectName("SecondaryBtn")
        self.change_data_dir_btn.setEnabled(self._migrate_data_dir_fn is not None)
        self.change_data_dir_btn.clicked.connect(self._change_data_dir)
        cache_row.addWidget(self.change_data_dir_btn)
        data_form.addRow("缓存目录：", cache_row)

        self.easyscholar_key_edit = QLineEdit(self._settings.easyscholar_key)
        self.easyscholar_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.easyscholar_key_edit.setPlaceholderText("可选：留空则直接使用内置离线期刊库")
        data_form.addRow("EasyScholar Key：", self.easyscholar_key_edit)
        sd_lay.addLayout(data_form)

        maint_row = QHBoxLayout()
        maint_row.setSpacing(8)
        cache_hint = QLabel("默认存于安装目录 user_data（不占 C 盘），修改自动迁移")
        cache_hint.setObjectName("MutedLabel")
        maint_row.addWidget(cache_hint, 1)

        export_btn = QPushButton("📤 导出收藏 .bib")
        export_btn.setObjectName("SecondaryBtn")
        export_btn.setToolTip("将所有收藏文献导出为标准 .bib 文件（适配 Zotero）")
        export_btn.clicked.connect(self.export_starred_bibtex_requested.emit)
        maint_row.addWidget(export_btn)

        clear_btn = QPushButton("🗑️ 清空未收藏缓存")
        clear_btn.setObjectName("SecondaryBtn")
        clear_btn.clicked.connect(self._confirm_clear_cache)
        maint_row.addWidget(clear_btn)
        sd_lay.addLayout(maint_row)
        layout.addWidget(sec_data)

        layout.addStretch(1)
        scroll.setWidget(page)
        return scroll

    def _open_data_dir(self) -> None:
        target = Path(self._current_data_dir)
        try:
            target.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))

    def _change_data_dir(self) -> None:
        if self._migrate_data_dir_fn is None:
            return
        chosen = QFileDialog.getExistingDirectory(
            self,
            "选择新的缓存存放目录",
            self._current_data_dir,
        )
        if not chosen:
            return
        chosen_path = Path(chosen).expanduser().resolve()
        if chosen_path == Path(self._current_data_dir).resolve():
            QMessageBox.information(self, "修改缓存目录", "所选目录与当前缓存目录相同，无需迁移。")
            return

        load_existing = False
        existing_db = chosen_path / DB_FILENAME
        if existing_db.exists():
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Question)
            box.setWindowTitle("目标目录已存在缓存数据库")
            box.setText(
                f"所选目录中已存在 {DB_FILENAME}：\n{chosen_path}\n\n"
                "请选择要将当前数据覆盖到该目录，还是直接加载该目录中已有的缓存数据："
            )
            btn_overwrite = box.addButton("迁移并覆盖", QMessageBox.ButtonRole.AcceptRole)
            btn_load = box.addButton("直接加载已有缓存", QMessageBox.ButtonRole.ActionRole)
            box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            clicked = box.clickedButton()
            if clicked == btn_overwrite:
                load_existing = False
            elif clicked == btn_load:
                load_existing = True
            else:
                return

        ok, msg = self._migrate_data_dir_fn(str(chosen_path), load_existing)
        if ok:
            self._current_data_dir = str(chosen_path)
            self.data_dir_edit.setText(self._current_data_dir)
            self.data_dir_edit.setToolTip(self._current_data_dir)
            extra = (
                "\n\n提示：已加载该目录原缓存，如需保留原目录中的订阅配置请点击「取消」关闭设置。"
                if load_existing
                else ""
            )
            QMessageBox.information(self, "缓存目录已更新", f"{msg}{extra}")
        else:
            QMessageBox.warning(self, "修改缓存目录失败", msg)

    def _confirm_clear_cache(self) -> None:
        ans = QMessageBox.question(
            self,
            "确认清理缓存",
            "将删除本地所有未收藏的文献缓存（收藏文献和订阅规则会保留）。是否继续？",
        )
        if ans == QMessageBox.StandardButton.Yes:
            self.clear_cache_requested.emit()

    # ------------------------------------------------------------------ Tab 3
    def _build_ai_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        intro = QLabel(
            "支持任何 OpenAI 兼容接口（DeepSeek、OpenAI、硅基流动、阿里云百炼、本地 Ollama 等），"
            "仅在你点击「生成速读」时调用并缓存到本地 SQLite。"
        )
        intro.setObjectName("MutedLabel")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        form = QFormLayout()
        form.setSpacing(10)

        self.ai_preset_combo = QComboBox()
        for preset_name in AI_PROVIDER_PRESETS:
            self.ai_preset_combo.addItem(preset_name)
        p_idx = self.ai_preset_combo.findText(self._settings.ai.provider_preset)
        self.ai_preset_combo.setCurrentIndex(p_idx if p_idx >= 0 else 0)
        self.ai_preset_combo.currentTextChanged.connect(self._on_ai_preset_changed)
        form.addRow("服务商预设：", self.ai_preset_combo)

        self.ai_base_url_edit = QLineEdit(self._settings.ai.base_url)
        self.ai_base_url_edit.setPlaceholderText("https://api.deepseek.com/v1")
        form.addRow("API Base URL：", self.ai_base_url_edit)

        self.ai_model_edit = QLineEdit(self._settings.ai.model)
        self.ai_model_edit.setPlaceholderText("deepseek-chat / gpt-4o-mini / qwen-plus")
        form.addRow("模型名称：", self.ai_model_edit)

        key_row = QHBoxLayout()
        self.ai_key_edit = QLineEdit(self._settings.ai.api_key)
        self.ai_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.ai_key_edit.setPlaceholderText("sk-...（本地 Ollama 可留空）")
        key_row.addWidget(self.ai_key_edit, 1)

        self.toggle_key_btn = QPushButton("显示")
        self.toggle_key_btn.setObjectName("SecondaryBtn")
        self.toggle_key_btn.setCheckable(True)
        self.toggle_key_btn.toggled.connect(self._toggle_api_key_visibility)
        key_row.addWidget(self.toggle_key_btn)
        form.addRow("API Key：", key_row)

        self.ai_prompt_edit = QPlainTextEdit(self._settings.ai.custom_prompt)
        self.ai_prompt_edit.setPlaceholderText("可选：自定义系统提示词（留空则使用默认科研速读模板）")
        self.ai_prompt_edit.setMaximumHeight(90)
        form.addRow("自定义提示词：", self.ai_prompt_edit)

        layout.addLayout(form)

        test_row = QHBoxLayout()
        self.ai_test_btn = QPushButton("🔌 测试 API 连接")
        self.ai_test_btn.setObjectName("SecondaryBtn")
        self.ai_test_btn.clicked.connect(self._run_ai_test)
        test_row.addWidget(self.ai_test_btn)

        self.ai_test_status = QLabel("")
        self.ai_test_status.setObjectName("MutedLabel")
        self.ai_test_status.setWordWrap(True)
        test_row.addWidget(self.ai_test_status, 1)
        layout.addLayout(test_row)

        layout.addStretch(1)
        return page

    # ------------------------------------------------------------------ Tab 4
    def _build_help_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 16, 16, 14)
        layout.setSpacing(14)

        # App branding header
        header = QHBoxLayout()
        header.setSpacing(14)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(build_app_icon(64).pixmap(60, 60))
        icon_lbl.setFixedSize(60, 60)
        icon_lbl.setScaledContents(True)
        header.addWidget(icon_lbl)

        title_col = QVBoxLayout()
        title_col.setSpacing(3)
        name_lbl = QLabel(f"{__app_name__}  v{__version__}")
        name_lbl.setStyleSheet("font-size: 18px; font-weight: 700;")
        title_col.addWidget(name_lbl)

        sub_lbl = QLabel("Windows 桌面最新文献追踪小组件 · 五源聚合 · 中英双语 · 离线 2.3 万刊分区")
        sub_lbl.setObjectName("MutedLabel")
        sub_lbl.setWordWrap(True)
        title_col.addWidget(sub_lbl)
        header.addLayout(title_col, 1)
        layout.addLayout(header)

        div1 = QFrame()
        div1.setObjectName("DividerLine")
        layout.addWidget(div1)

        # Help actions: Manual, Update Check, Issue Feedback, GitHub
        actions_title = QLabel("说明文档与软件更新")
        actions_title.setStyleSheet("font-size: 13.5px; font-weight: 700;")
        layout.addWidget(actions_title)

        action_row = QHBoxLayout()
        action_row.setSpacing(8)

        self.open_manual_btn = QPushButton("📖 打开使用说明书（图文版）")
        self.open_manual_btn.setObjectName("PrimaryBtn")
        self.open_manual_btn.clicked.connect(self.open_manual_requested.emit)
        action_row.addWidget(self.open_manual_btn)

        self.check_update_btn = QPushButton(f"⬆️ 检查更新 (v{__version__})")
        self.check_update_btn.setObjectName("SecondaryBtn")
        self.check_update_btn.clicked.connect(self.check_update_requested.emit)
        action_row.addWidget(self.check_update_btn)

        issue_btn = QPushButton("🐛 反馈问题 / 提建议")
        issue_btn.setObjectName("SecondaryBtn")
        issue_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(ISSUES_URL)))
        action_row.addWidget(issue_btn)

        action_row.addStretch(1)
        layout.addLayout(action_row)

        manual_hint = QLabel(
            "说明文档包含功能总览、中英文检索式、离线 ISSN 简写查刊、顶刊预设、AI 速读、Zotero 导出与缓存目录管理。"
        )
        manual_hint.setObjectName("MutedLabel")
        manual_hint.setWordWrap(True)
        layout.addWidget(manual_hint)

        div2 = QFrame()
        div2.setObjectName("DividerLine")
        layout.addWidget(div2)

        # Author & Open-Source Attribution
        author_title = QLabel("作者信息与开源致谢")
        author_title.setStyleSheet("font-size: 13.5px; font-weight: 700;")
        layout.addWidget(author_title)

        self.author_info_lbl = QLabel()
        self.author_info_lbl.setTextFormat(Qt.TextFormat.RichText)
        self.author_info_lbl.setOpenExternalLinks(True)
        self.author_info_lbl.setWordWrap(True)
        self.author_info_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self._refresh_help_author_html(self._selected_theme)
        layout.addWidget(self.author_info_lbl)

        layout.addStretch(1)
        return page

    def _refresh_help_author_html(self, theme: str) -> None:
        if not hasattr(self, "author_info_lbl"):
            return
        accent = get_theme_palette(theme)["accent"]
        self.author_info_lbl.setText(
            f"<p style='line-height:1.85; margin:0;'>"
            f"<b>作者：</b>王宇州、<a href='{AUTHOR_URL}' style='color:{accent}; text-decoration:none;'>杨世鑫</a><br/>"
            f"<b>GitHub 仓库：</b><a href='{REPO_URL}' style='color:{accent}; text-decoration:none;'>{REPO_URL}</a><br/>"
            f"<b>开源协议：</b>MIT License（欢迎 Star、提交 Issue 与 Pull Request 共同维护）<br/>"
            f"<b>文献数据源：</b>arXiv · OpenAlex · PubMed · Crossref · 通用 RSS<br/>"
            f"<b>期刊指标库：</b>内置 22,980 本期刊离线索引（JCR 2025 IF/分区 + 2026 新锐分区，致谢 lcpmgh/journal）"
            f"</p>"
        )

    def _on_opacity_changed(self, value: int) -> None:
        self.opacity_val_lbl.setText(f"{value}%")
        self.opacity_preview_requested.emit(value / 100.0)

    def _on_theme_card_clicked(self, theme_key: str) -> None:
        self._selected_theme = get_theme_spec(theme_key)["key"]
        for key, card in self._theme_cards.items():
            card.set_selected(key == self._selected_theme)
        self.setStyleSheet(build_stylesheet(self._selected_theme))
        self._refresh_help_author_html(self._selected_theme)
        self.theme_preview_requested.emit(self._selected_theme)

    def _on_ai_preset_changed(self, preset_name: str) -> None:
        preset = AI_PROVIDER_PRESETS.get(preset_name)
        if not preset:
            return
        if preset["base_url"]:
            self.ai_base_url_edit.setText(preset["base_url"])
        if preset["model"]:
            self.ai_model_edit.setText(preset["model"])

    def _toggle_api_key_visibility(self, visible: bool) -> None:
        self.ai_key_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password
        )
        self.toggle_key_btn.setText("隐藏" if visible else "显示")

    def _collect_ai_settings(self) -> AISettings:
        return AISettings(
            provider_preset=self.ai_preset_combo.currentText(),
            base_url=self.ai_base_url_edit.text().strip(),
            api_key=self.ai_key_edit.text().strip(),
            model=self.ai_model_edit.text().strip(),
            temperature=self._settings.ai.temperature,
            custom_prompt=self.ai_prompt_edit.toPlainText().strip(),
        )

    def _run_ai_test(self) -> None:
        ai_cfg = self._collect_ai_settings()
        self.ai_test_btn.setEnabled(False)
        self.ai_test_status.setText("正在连接测试...")

        self._test_worker = AITestWorker(ai_cfg, self)
        self._test_worker.finished_ok.connect(self._on_ai_test_ok)
        self._test_worker.finished_err.connect(self._on_ai_test_err)
        self._test_worker.start()

    def _on_ai_test_ok(self, reply: str) -> None:
        self.ai_test_btn.setEnabled(True)
        self.ai_test_status.setText(f"✓ 连接成功：{reply[:60]}")

    def _on_ai_test_err(self, err: str) -> None:
        self.ai_test_btn.setEnabled(True)
        self.ai_test_status.setText(f"✕ 测试失败：{err[:120]}")

    # ------------------------------------------------------------------ Save
    def _on_save(self) -> None:
        # Validate that every topic has at least a keyword, ISSN, or RSS URL
        valid_topics: list[TopicSubscription] = []
        for t in self._topics:
            if not t.has_fetch_target():
                QMessageBox.warning(
                    self,
                    "订阅内容为空",
                    f"方向「{t.name}」至少需要填写检索关键词、期刊 ISSN 或 RSS 链接中的一项。",
                )
                self.tabs.setCurrentIndex(0)
                return
            if not t.sources:
                t.sources = list(KEYWORD_SOURCES)
            valid_topics.append(t)

        self._topics = valid_topics
        self._settings.desktop_mode = str(self.mode_combo.currentData() or DESKTOP_MODE_NORMAL)
        self._settings.opacity = self.opacity_slider.value() / 100.0
        self._settings.theme = self._selected_theme
        self._settings.refresh_interval_minutes = int(self.refresh_combo.currentData() or 60)
        self._settings.lookback_days = int(self.lookback_combo.currentData() or 180)
        self._settings.edge_snap = self.edge_snap_cb.isChecked()
        self._settings.edge_auto_hide = self.edge_hide_cb.isChecked()
        self._settings.notify_new_papers = self.notify_cb.isChecked()
        self._settings.autostart = self.autostart_cb.isChecked()
        self._settings.bilingual_titles = self.bilingual_cb.isChecked()
        self._settings.easyscholar_key = self.easyscholar_key_edit.text().strip()
        self._settings.ai = self._collect_ai_settings()
        self.accept()

    def result_topics(self) -> list[TopicSubscription]:
        return self._topics

    def result_settings(self) -> AppSettings:
        return self._settings
