from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..models import SOURCE_ARXIV, SOURCE_CROSSREF, SOURCE_OPENALEX, SOURCE_PUBMED, SOURCE_RSS


class MainWidgetUIMixin:
    """Builds the frameless translucent widget layout for PaperPulseWidget."""

    def _build_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(6, 6, 6, 6)

        self.shell = QFrame()
        self.shell.setObjectName("WidgetShell")
        root_layout.addWidget(self.shell)

        shell_layout = QVBoxLayout(self.shell)
        shell_layout.setContentsMargins(12, 10, 12, 8)
        shell_layout.setSpacing(8)

        shell_layout.addWidget(self._build_title_bar())
        shell_layout.addWidget(self._build_divider())
        shell_layout.addLayout(self._build_topic_strip())
        shell_layout.addLayout(self._build_search_row())
        shell_layout.addWidget(self._build_search_banner())
        shell_layout.addWidget(self._build_update_banner())
        shell_layout.addLayout(self._build_filter_row())
        shell_layout.addWidget(self._build_feed_area(), 1)
        shell_layout.addWidget(self._build_divider())
        shell_layout.addLayout(self._build_footer())

    @staticmethod
    def _build_divider() -> QFrame:
        line = QFrame()
        line.setObjectName("DividerLine")
        return line

    def _build_title_bar(self) -> QFrame:
        self.title_bar = QFrame()
        row = QHBoxLayout(self.title_bar)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(5)

        brand_icon = QLabel()
        brand_icon.setPixmap(self.app_icon.pixmap(20, 20))
        brand_icon.setFixedSize(20, 20)
        brand_icon.setScaledContents(True)
        row.addWidget(brand_icon)

        brand = QLabel("PaperPulse")
        brand.setObjectName("TitleBrand")
        brand.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        row.addWidget(brand)

        self.unread_badge = QLabel("0 未读")
        self.unread_badge.setObjectName("UnreadBadge")
        self.unread_badge.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        row.addWidget(self.unread_badge)
        row.addStretch(1)

        self.mode_btn = QPushButton("常规")
        self.mode_btn.setObjectName("IconBtn")
        self.mode_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.mode_btn.setToolTip("点击切换桌面层级：贴壁底层 / 常规悬浮 / 始终置顶")
        row.addWidget(self.mode_btn)

        self.autohide_btn = QPushButton("⇄")
        self.autohide_btn.setObjectName("IconBtn")
        self.autohide_btn.setCheckable(True)
        self.autohide_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.autohide_btn.setToolTip("停靠屏幕边缘时自动隐藏（悬停边缘滑出）")
        row.addWidget(self.autohide_btn)

        self.refresh_btn = QPushButton("↻")
        self.refresh_btn.setObjectName("IconBtn")
        self.refresh_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.refresh_btn.setToolTip("立即抓取最新文献")
        row.addWidget(self.refresh_btn)

        self.settings_btn = QPushButton("⚙")
        self.settings_btn.setObjectName("IconBtn")
        self.settings_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.settings_btn.setToolTip("设置、方向订阅、AI 配置与帮助")
        row.addWidget(self.settings_btn)

        self.hide_btn = QPushButton("—")
        self.hide_btn.setObjectName("IconBtn")
        self.hide_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.hide_btn.setToolTip("最小化到系统托盘")
        row.addWidget(self.hide_btn)
        return self.title_bar

    def _build_topic_strip(self) -> QHBoxLayout:
        strip_row = QHBoxLayout()
        strip_row.setSpacing(6)

        self.topic_scroll = QScrollArea()
        self.topic_scroll.setWidgetResizable(True)
        self.topic_scroll.setFixedHeight(38)
        self.topic_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.topic_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        self.topic_bar_widget = QWidget()
        self.topic_bar_layout = QHBoxLayout(self.topic_bar_widget)
        self.topic_bar_layout.setContentsMargins(2, 2, 2, 4)
        self.topic_bar_layout.setSpacing(6)
        self.topic_scroll.setWidget(self.topic_bar_widget)
        strip_row.addWidget(self.topic_scroll, 1)

        self.add_topic_btn = QPushButton("＋")
        self.add_topic_btn.setObjectName("IconBtn")
        self.add_topic_btn.setFixedSize(28, 28)
        self.add_topic_btn.setStyleSheet("padding: 0px; font-size: 14px; font-weight: 700;")
        self.add_topic_btn.setToolTip("管理或新增研究方向订阅")
        strip_row.addWidget(self.add_topic_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        return strip_row

    def _build_search_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(6)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("SearchInput")
        self.search_input.setPlaceholderText("筛选本地，或输入中英文关键词(、/,分隔) / ISSN / RSS 回车即搜...")
        self.search_input.setClearButtonEnabled(True)
        row.addWidget(self.search_input, 1)

        self.live_search_btn = QPushButton("全网搜")
        self.live_search_btn.setObjectName("PrimaryBtn")
        self.live_search_btn.setToolTip("即时检索关键词、输入期刊 ISSN 追更，或直接贴入 RSS 链接预览")
        row.addWidget(self.live_search_btn)
        return row

    def _build_search_banner(self) -> QFrame:
        self.search_banner = QFrame()
        self.search_banner.setObjectName("SearchBanner")
        self.search_banner.setVisible(False)
        row = QHBoxLayout(self.search_banner)
        row.setContentsMargins(9, 5, 9, 5)
        row.setSpacing(6)

        self.search_banner_lbl = QLabel("")
        self.search_banner_lbl.setStyleSheet("font-size: 11.5px; font-weight: 600;")
        row.addWidget(self.search_banner_lbl, 1)

        self.subscribe_query_btn = QPushButton("＋ 订阅此方向")
        self.subscribe_query_btn.setObjectName("PrimaryBtn")
        row.addWidget(self.subscribe_query_btn)

        self.exit_search_btn = QPushButton("返回")
        self.exit_search_btn.setObjectName("SecondaryBtn")
        row.addWidget(self.exit_search_btn)
        return self.search_banner

    def _build_update_banner(self) -> QFrame:
        self.update_banner = QFrame()
        self.update_banner.setObjectName("SearchBanner")
        self.update_banner.setVisible(False)
        row = QHBoxLayout(self.update_banner)
        row.setContentsMargins(9, 5, 9, 5)
        row.setSpacing(6)

        self.update_banner_lbl = QLabel("")
        self.update_banner_lbl.setStyleSheet("font-size: 11.5px; font-weight: 600;")
        row.addWidget(self.update_banner_lbl, 1)

        self.view_update_btn = QPushButton("立即更新")
        self.view_update_btn.setObjectName("PrimaryBtn")
        row.addWidget(self.view_update_btn)

        self.dismiss_update_btn = QPushButton("✕")
        self.dismiss_update_btn.setObjectName("IconBtn")
        self.dismiss_update_btn.setToolTip("本次暂不提示")
        row.addWidget(self.dismiss_update_btn)
        return self.update_banner

    def _build_filter_row(self) -> QVBoxLayout:
        box = QVBoxLayout()
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)

        # Row 1: Source filter pills inside a sleek borderless horizontal scroll area (zero crowding)
        self.source_scroll = QScrollArea()
        self.source_scroll.setWidgetResizable(True)
        self.source_scroll.setFixedHeight(34)
        self.source_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.source_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        source_container = QWidget()
        source_row = QHBoxLayout(source_container)
        source_row.setContentsMargins(2, 1, 2, 3)
        source_row.setSpacing(6)

        self.source_buttons: dict[str, QPushButton] = {}
        for key, label in (
            ("all", "全部源"),
            (SOURCE_ARXIV, "arXiv"),
            (SOURCE_OPENALEX, "OpenAlex"),
            (SOURCE_PUBMED, "PubMed"),
            (SOURCE_CROSSREF, "Crossref"),
            (SOURCE_RSS, "RSS"),
        ):
            btn = QPushButton(label)
            btn.setObjectName("PillBtn")
            btn.setCheckable(True)
            btn.setChecked(key == "all")
            btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            btn.setToolTip(
                "显示全部数据源（点击清除多选）"
                if key == "all"
                else f"筛选 {label}（支持多选，再次点击取消）"
            )
            self.source_buttons[key] = btn
            source_row.addWidget(btn)
        source_row.addStretch(1)
        self.source_scroll.setWidget(source_container)
        box.addWidget(self.source_scroll)

        # Row 2: Unread toggle, Top-Journal toggle, sort dropdown, and mark-all-read action
        ctrl_row = QHBoxLayout()
        ctrl_row.setContentsMargins(0, 0, 0, 0)
        ctrl_row.setSpacing(6)

        self.unread_only_btn = QPushButton("仅未读")
        self.unread_only_btn.setObjectName("PillBtn")
        self.unread_only_btn.setCheckable(True)
        self.unread_only_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        ctrl_row.addWidget(self.unread_only_btn)

        self.top_journal_btn = QPushButton("仅顶刊")
        self.top_journal_btn.setObjectName("PillBtn")
        self.top_journal_btn.setCheckable(True)
        self.top_journal_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.top_journal_btn.setToolTip("仅显示 JCR Q1 或 2026 新锐 1 区期刊论文")
        ctrl_row.addWidget(self.top_journal_btn)

        self.sort_combo = QComboBox()
        self.sort_combo.addItem("最新发表", "date")
        self.sort_combo.addItem("按影响因子", "impact_factor")
        self.sort_combo.addItem("最高引用", "citations")
        self.sort_combo.setMinimumWidth(96)
        self.sort_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        ctrl_row.addWidget(self.sort_combo)

        ctrl_row.addStretch(1)

        self.mark_all_read_btn = QPushButton("✓ 全部已读")
        self.mark_all_read_btn.setObjectName("IconBtn")
        self.mark_all_read_btn.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.mark_all_read_btn.setToolTip("将当前列表全部标记为已读")
        ctrl_row.addWidget(self.mark_all_read_btn)
        box.addLayout(ctrl_row)
        return box

    def _build_feed_area(self) -> QScrollArea:
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setMinimumWidth(0)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.cards_container = QWidget()
        self.cards_container.setMinimumWidth(0)
        self.cards_layout = QVBoxLayout(self.cards_container)
        self.cards_layout.setContentsMargins(0, 3, 4, 3)
        self.cards_layout.setSpacing(8)
        self.cards_layout.addStretch(1)
        self.scroll_area.setWidget(self.cards_container)
        return self.scroll_area

    def _build_footer(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(2, 0, 0, 0)
        row.setSpacing(6)

        self.status_lbl = QLabel("准备就绪")
        self.status_lbl.setObjectName("MutedLabel")
        self.status_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.status_lbl.setMinimumWidth(0)
        row.addWidget(self.status_lbl, 1)

        self.export_bib_btn = QPushButton("导出 .bib")
        self.export_bib_btn.setObjectName("IconBtn")
        self.export_bib_btn.setToolTip("将当前筛选或收藏的文献导出为 .bib（适配 Zotero）")
        row.addWidget(self.export_bib_btn)

        grip = QSizeGrip(self)
        row.addWidget(grip, 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)
        return row
