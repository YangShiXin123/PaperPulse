from __future__ import annotations

import html

from PySide6.QtCore import QPoint, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication, QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizeGrip,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..bibtex import paper_to_bibtex
from ..models import Paper, SOURCE_LABELS
from ..translator import has_chinese
from .theme import (
    build_journal_badge_specs,
    get_source_badge_style,
    get_theme_palette,
)


class PaperDetailWindow(QWidget):
    """Floating glass side-drawer displaying abstract, AI Chinese summary, and BibTeX."""

    star_toggled = Signal(str, bool)
    read_toggled = Signal(str, bool)
    ai_summary_requested = Signal(str, bool)  # paper_id, force_refresh
    abstract_translate_requested = Signal(str)  # paper_id
    open_ai_settings_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._paper: Paper | None = None
        self._drag_offset: QPoint | None = None
        self._ai_configured = False
        self._bib_visible = False
        self._abs_showing_zh = False
        self._theme = "dark"

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.resize(470, 660)
        self.setMinimumSize(380, 460)

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(6, 6, 6, 6)

        self.shell = QFrame()
        self.shell.setObjectName("DetailShell")
        root_layout.addWidget(self.shell)

        shell_layout = QVBoxLayout(self.shell)
        shell_layout.setContentsMargins(16, 14, 16, 11)
        shell_layout.setSpacing(11)

        # Header (draggable)
        self.header_bar = QFrame()
        header_layout = QHBoxLayout(self.header_bar)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(6)

        self.badges_layout = QHBoxLayout()
        self.badges_layout.setSpacing(5)
        header_layout.addLayout(self.badges_layout)

        self.date_label = QLabel("")
        self.date_label.setObjectName("MutedLabel")
        header_layout.addWidget(self.date_label)

        header_layout.addStretch(1)

        close_btn = QPushButton("✕")
        close_btn.setObjectName("IconBtn")
        close_btn.setToolTip("关闭详情 (Esc)")
        close_btn.clicked.connect(self.hide)
        header_layout.addWidget(close_btn)
        shell_layout.addWidget(self.header_bar)

        # Journal metrics row (IF / JCR / XinRui)
        self.journal_metrics_bar = QWidget()
        self.journal_metrics_layout = QHBoxLayout(self.journal_metrics_bar)
        self.journal_metrics_layout.setContentsMargins(0, 0, 0, 0)
        self.journal_metrics_layout.setSpacing(6)
        self.journal_metrics_bar.setVisible(False)
        shell_layout.addWidget(self.journal_metrics_bar)

        # Title (Chinese on top, English underneath)
        self.title_zh_label = QLabel("")
        self.title_zh_label.setWordWrap(True)
        self.title_zh_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.title_zh_label.setStyleSheet("font-size: 14.5px; font-weight: 700;")
        self.title_zh_label.setVisible(False)
        shell_layout.addWidget(self.title_zh_label)

        self.title_label = QLabel("")
        self.title_label.setObjectName("CardTitleZh")
        self.title_label.setWordWrap(True)
        self.title_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.title_label.setStyleSheet("font-size: 13px; font-weight: 500;")
        shell_layout.addWidget(self.title_label)

        # Authors + Venue + IDs
        self.meta_label = QLabel("")
        self.meta_label.setObjectName("MutedLabel")
        self.meta_label.setWordWrap(True)
        self.meta_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        shell_layout.addWidget(self.meta_label)

        # Action row
        action_row = QHBoxLayout()
        action_row.setSpacing(6)

        self.open_url_btn = QPushButton("🌐 原文")
        self.open_url_btn.setObjectName("PrimaryBtn")
        self.open_url_btn.clicked.connect(self._open_url)
        action_row.addWidget(self.open_url_btn)

        self.open_pdf_btn = QPushButton("📄 PDF")
        self.open_pdf_btn.setObjectName("SecondaryBtn")
        self.open_pdf_btn.clicked.connect(self._open_pdf)
        action_row.addWidget(self.open_pdf_btn)

        self.copy_bib_btn = QPushButton("📋 BibTeX")
        self.copy_bib_btn.setObjectName("SecondaryBtn")
        self.copy_bib_btn.clicked.connect(self._copy_bibtex)
        action_row.addWidget(self.copy_bib_btn)

        self.star_btn = QPushButton("☆ 收藏")
        self.star_btn.setObjectName("SecondaryBtn")
        self.star_btn.clicked.connect(self._toggle_star)
        action_row.addWidget(self.star_btn)

        self.read_btn = QPushButton("标为未读")
        self.read_btn.setObjectName("SecondaryBtn")
        self.read_btn.clicked.connect(self._toggle_read)
        action_row.addWidget(self.read_btn)

        action_row.addStretch(1)
        shell_layout.addLayout(action_row)

        # Abstract box (top, primary reading area)
        abs_box = QFrame()
        abs_box.setObjectName("AbstractBox")
        abs_layout = QVBoxLayout(abs_box)
        abs_layout.setContentsMargins(12, 10, 12, 10)
        abs_layout.setSpacing(6)

        abs_header = QHBoxLayout()
        self.abs_title_label = QLabel("📄 原文摘要 (Abstract)")
        self.abs_title_label.setStyleSheet("font-size: 12.5px; font-weight: 700;")
        abs_header.addWidget(self.abs_title_label)
        abs_header.addStretch(1)

        self.translate_abs_btn = QPushButton("🌐 查看中文")
        self.translate_abs_btn.setObjectName("IconBtn")
        self.translate_abs_btn.setToolTip("默认自动免 Key 翻译为中文摘要并缓存到本地，点击可在中/英文间切换")
        self.translate_abs_btn.clicked.connect(self._on_translate_abstract_clicked)
        abs_header.addWidget(self.translate_abs_btn)

        self.bib_toggle_btn = QPushButton("预览 BibTeX")
        self.bib_toggle_btn.setObjectName("IconBtn")
        self.bib_toggle_btn.clicked.connect(self._toggle_bib_preview)
        abs_header.addWidget(self.bib_toggle_btn)
        abs_layout.addLayout(abs_header)

        self.abstract_browser = QTextBrowser()
        self.abstract_browser.setMinimumHeight(135)
        abs_layout.addWidget(self.abstract_browser)
        shell_layout.addWidget(abs_box, 3)

        # AI Summary box (below abstract)
        ai_box = QFrame()
        ai_box.setObjectName("AIBox")
        ai_layout = QVBoxLayout(ai_box)
        ai_layout.setContentsMargins(12, 10, 12, 10)
        ai_layout.setSpacing(6)

        ai_header = QHBoxLayout()
        self.ai_title_label = QLabel("✨ AI 中文翻译与要点提炼")
        self.ai_title_label.setStyleSheet("font-size: 12.5px; font-weight: 700; color: #A78BFA;")
        ai_header.addWidget(self.ai_title_label)
        ai_header.addStretch(1)

        self.ai_config_btn = QPushButton("配置 API")
        self.ai_config_btn.setObjectName("IconBtn")
        self.ai_config_btn.clicked.connect(self.open_ai_settings_requested.emit)
        ai_header.addWidget(self.ai_config_btn)

        self.ai_run_btn = QPushButton("生成速读")
        self.ai_run_btn.setObjectName("PrimaryBtn")
        self.ai_run_btn.clicked.connect(self._request_ai_summary)
        ai_header.addWidget(self.ai_run_btn)
        ai_layout.addLayout(ai_header)

        self.ai_browser = QTextBrowser()
        self.ai_browser.setOpenExternalLinks(True)
        self.ai_browser.setMinimumHeight(120)
        ai_layout.addWidget(self.ai_browser)
        shell_layout.addWidget(ai_box, 2)

        # Footer resize grip
        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        self.status_hint = QLabel("拖动顶部栏可移动此速读卡片")
        self.status_hint.setObjectName("MutedLabel")
        footer.addWidget(self.status_hint)
        footer.addStretch(1)
        grip = QSizeGrip(self)
        footer.addWidget(grip, 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)
        shell_layout.addLayout(footer)

    @property
    def current_paper_id(self) -> str:
        return self._paper.paper_id if self._paper else ""

    def set_ai_configured(self, configured: bool) -> None:
        self._ai_configured = configured
        if self._paper and not self._paper.ai_summary:
            self._render_ai_placeholder()

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        pal = get_theme_palette(theme)
        self.ai_title_label.setStyleSheet(
            f"font-size: 12.5px; font-weight: 700; color: {pal['ai_accent']};"
        )
        doc_css = (
            f"body, p, li {{ line-height: 145%; color: {pal['text']}; }} "
            f"a {{ color: {pal['accent']}; text-decoration: none; }}"
        )
        self.abstract_browser.document().setDefaultStyleSheet(doc_css)
        self.ai_browser.document().setDefaultStyleSheet(doc_css)
        if self._paper is not None:
            self._rebuild_badges(self._paper)
            if not self._bib_visible:
                self._render_abstract_view()

    def _rebuild_badges(self, paper: Paper) -> None:
        while self.badges_layout.count():
            item = self.badges_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for src in paper.sources:
            fg, bg = get_source_badge_style(src, self._theme)
            badge = QLabel(SOURCE_LABELS.get(src, src))
            badge.setStyleSheet(
                f"color: {fg}; background-color: {bg}; font-size: 10.5px; "
                "font-weight: 600; padding: 2px 8px; border-radius: 6px;"
            )
            self.badges_layout.addWidget(badge)

        while self.journal_metrics_layout.count():
            item = self.journal_metrics_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        metric_specs = build_journal_badge_specs(paper, theme=self._theme)
        if metric_specs:
            for label_text, fg, bg, tip in metric_specs:
                pill = QLabel(label_text)
                pill.setToolTip(tip)
                pill.setStyleSheet(
                    f"color: {fg}; background-color: {bg}; font-size: 11px; "
                    "font-weight: 700; padding: 2px 8px; border-radius: 6px;"
                )
                self.journal_metrics_layout.addWidget(pill)
            if paper.xr_category:
                cat_lbl = QLabel(f"学科：{paper.xr_category}")
                cat_lbl.setObjectName("MutedLabel")
                self.journal_metrics_layout.addWidget(cat_lbl)
            self.journal_metrics_layout.addStretch(1)
            self.journal_metrics_bar.setVisible(True)
        else:
            self.journal_metrics_bar.setVisible(False)

    def show_paper(
        self,
        paper: Paper,
        *,
        ai_configured: bool,
        anchor_widget: QWidget | None = None,
        auto_translate_zh: bool = True,
    ) -> None:
        self._paper = paper
        self._ai_configured = ai_configured
        self._bib_visible = False
        self.bib_toggle_btn.setText("预览 BibTeX")
        self.status_hint.setText("拖动顶部栏可移动此速读卡片")

        self._rebuild_badges(paper)

        meta_date = paper.published_date or "日期未知"
        if paper.citation_count > 0:
            meta_date += f"  ·  ✦ {paper.citation_count} 引用"
        self.date_label.setText(meta_date)

        has_zh = bool(paper.title_zh and paper.title_zh != paper.title)
        if has_zh:
            self.title_zh_label.setText(paper.title_zh)
            self.title_zh_label.setVisible(True)
            self.title_label.setStyleSheet("font-size: 12.5px; font-weight: 500;")
        else:
            self.title_zh_label.setVisible(False)
            self.title_label.setStyleSheet("font-size: 14.5px; font-weight: 700;")
        self.title_label.setText(paper.title)

        extras = []
        if paper.venue:
            extras.append(paper.venue)
        if paper.doi:
            extras.append(f"DOI: {paper.doi}")
        if paper.arxiv_id:
            extras.append(f"arXiv: {paper.arxiv_id}")
        if paper.pmid:
            extras.append(f"PMID: {paper.pmid}")
        self.meta_label.setText(" · ".join(extras))
        self.meta_label.setVisible(bool(extras))

        self.open_url_btn.setEnabled(bool(paper.primary_link))
        self.open_pdf_btn.setEnabled(bool(paper.pdf_url))
        self.star_btn.setText("★ 已收藏" if paper.is_starred else "☆ 收藏")
        self.read_btn.setText("标为未读" if paper.is_read else "标为已读")

        raw_abs = (paper.abstract or "").strip()
        already_zh_src = bool(raw_abs and has_chinese(raw_abs))
        need_auto_translate = False

        if paper.abstract_zh:
            self._abs_showing_zh = True
            self.translate_abs_btn.setVisible(True)
            self.translate_abs_btn.setEnabled(True)
        elif already_zh_src:
            self._abs_showing_zh = False
            self.translate_abs_btn.setVisible(False)
        elif raw_abs:
            self._abs_showing_zh = False
            self.translate_abs_btn.setVisible(True)
            self.translate_abs_btn.setEnabled(True)
            need_auto_translate = bool(auto_translate_zh)
        else:
            self._abs_showing_zh = False
            self.translate_abs_btn.setVisible(True)
            self.translate_abs_btn.setEnabled(False)

        self._render_abstract_view()

        if paper.ai_summary:
            self.ai_browser.setMarkdown(paper.ai_summary)
            self.ai_run_btn.setText("重新生成")
            self.ai_run_btn.setEnabled(True)
        else:
            self._render_ai_placeholder()

        if anchor_widget is not None and not self.isVisible():
            self._position_beside(anchor_widget)

        self.show()
        self.raise_()

        if need_auto_translate:
            self.set_abstract_translating(paper.paper_id)
            self.abstract_translate_requested.emit(paper.paper_id)

    def _render_ai_placeholder(self) -> None:
        self.ai_run_btn.setText("生成速读")
        self.ai_run_btn.setEnabled(True)
        if self._ai_configured:
            self.ai_browser.setMarkdown(
                "*点击右上角「生成速读」，将使用你配置的 AI 模型自动翻译摘要并提炼核心方法与结论（结果会自动缓存到本地）。*"
            )
        else:
            self.ai_browser.setMarkdown(
                "*尚未配置 AI API。点击「配置 API」填写 DeepSeek / OpenAI / 硅基流动 / 通义千问 或本地 Ollama 地址，即可一键中文翻译与提炼。*"
            )

    def set_ai_loading(self, paper_id: str) -> None:
        if self._paper and self._paper.paper_id == paper_id:
            self.ai_run_btn.setEnabled(False)
            self.ai_run_btn.setText("生成中...")
            self.ai_browser.setMarkdown("*正在调用 AI 模型分析论文并生成中文速读笔记，请稍候...*")

    def set_ai_result(self, paper_id: str, summary: str) -> None:
        if self._paper and self._paper.paper_id == paper_id:
            self._paper.ai_summary = summary
            self.ai_browser.setMarkdown(summary)
            self.ai_run_btn.setEnabled(True)
            self.ai_run_btn.setText("重新生成")

    def set_ai_error(self, paper_id: str, error_msg: str) -> None:
        if self._paper and self._paper.paper_id == paper_id:
            self.ai_browser.setPlainText(f"AI 生成失败：\n{error_msg}")
            self.ai_run_btn.setEnabled(True)
            self.ai_run_btn.setText("重试")

    def _render_abstract_view(self) -> None:
        if not self._paper:
            return
        pal = get_theme_palette(self._theme)
        if self._abs_showing_zh and self._paper.abstract_zh:
            body_html = html.escape(self._paper.abstract_zh).replace("\n", "<br/>")
            self.abstract_browser.setHtml(
                f"<div style='line-height: 148%; color: {pal['text']};'>{body_html}</div>"
            )
            self.abs_title_label.setText("📄 中文摘要 (Abstract)")
            self.translate_abs_btn.setText("查看英文")
        else:
            self._abs_showing_zh = False
            raw = self._paper.abstract or "该文献暂未返回摘要内容，可点击上方「原文」查看。"
            body_html = html.escape(raw).replace("\n", "<br/>")
            self.abstract_browser.setHtml(
                f"<div style='line-height: 140%; color: {pal['text']};'>{body_html}</div>"
            )
            self.abs_title_label.setText("📄 原文摘要 (Abstract)")
            self.translate_abs_btn.setText("🌐 查看中文")

    def _on_translate_abstract_clicked(self) -> None:
        if not self._paper or not self._paper.abstract:
            return
        if self._bib_visible:
            self._bib_visible = False
            self.bib_toggle_btn.setText("预览 BibTeX")
        if self._paper.abstract_zh:
            self._abs_showing_zh = not self._abs_showing_zh
            self._render_abstract_view()
            return
        self.abstract_translate_requested.emit(self._paper.paper_id)

    def set_abstract_translating(self, paper_id: str) -> None:
        if self._paper and self._paper.paper_id == paper_id:
            self.translate_abs_btn.setEnabled(False)
            self.translate_abs_btn.setText("翻译中...")
            self.status_hint.setText("正在自动免费翻译中文摘要，请稍候...")

    def set_abstract_zh_result(self, paper_id: str, abstract_zh: str) -> None:
        if self._paper and self._paper.paper_id == paper_id:
            self._paper.abstract_zh = abstract_zh
            self._abs_showing_zh = True
            self.translate_abs_btn.setEnabled(True)
            if not self._bib_visible:
                self._render_abstract_view()
            self.status_hint.setText("✓ 中文摘要已生成并缓存到本地（点「查看英文」可切回原文）")

    def set_abstract_zh_error(self, paper_id: str, error_msg: str) -> None:
        if self._paper and self._paper.paper_id == paper_id:
            self.translate_abs_btn.setEnabled(True)
            self.translate_abs_btn.setText("🌐 查看中文")
            self.status_hint.setText(f"自动翻译暂不可用，可点击「查看中文」重试：{error_msg[:48]}")

    def _position_beside(self, anchor: QWidget) -> None:
        screen = anchor.screen() or QGuiApplication.primaryScreen()
        avail = screen.availableGeometry()
        ag = anchor.frameGeometry()
        gap = 10

        # Prefer opening on the side with more space
        left_space = ag.left() - avail.left()
        right_space = avail.right() - ag.right()

        if left_space >= self.width() + gap or left_space > right_space:
            x = max(avail.left() + 8, ag.left() - self.width() - gap)
        else:
            x = min(avail.right() - self.width() - 8, ag.right() + gap)

        y = max(avail.top() + 8, min(ag.top(), avail.bottom() - self.height() - 8))
        self.move(x, y)

    def _open_url(self) -> None:
        if self._paper and self._paper.primary_link:
            QDesktopServices.openUrl(QUrl(self._paper.primary_link))

    def _open_pdf(self) -> None:
        if self._paper and self._paper.pdf_url:
            QDesktopServices.openUrl(QUrl(self._paper.pdf_url))

    def _copy_bibtex(self) -> None:
        if not self._paper:
            return
        bib = paper_to_bibtex(self._paper)
        QGuiApplication.clipboard().setText(bib)
        self.copy_bib_btn.setText("✓ 已复制")
        self.status_hint.setText("BibTeX 已复制到剪贴板，可直接粘贴导入 Zotero")
        QTimer.singleShot(1800, lambda: self.copy_bib_btn.setText("📋 BibTeX"))

    def _toggle_bib_preview(self) -> None:
        if not self._paper:
            return
        self._bib_visible = not self._bib_visible
        if self._bib_visible:
            self.abstract_browser.setPlainText(paper_to_bibtex(self._paper, include_abstract=False))
            self.bib_toggle_btn.setText("返回摘要")
        else:
            self._render_abstract_view()
            self.bib_toggle_btn.setText("预览 BibTeX")

    def _toggle_star(self) -> None:
        if not self._paper:
            return
        new_val = not self._paper.is_starred
        self._paper.is_starred = new_val
        self.star_btn.setText("★ 已收藏" if new_val else "☆ 收藏")
        self.star_toggled.emit(self._paper.paper_id, new_val)

    def _toggle_read(self) -> None:
        if not self._paper:
            return
        new_val = not self._paper.is_read
        self._paper.is_read = new_val
        self.read_btn.setText("标为未读" if new_val else "标为已读")
        self.read_toggled.emit(self._paper.paper_id, new_val)

    def _request_ai_summary(self) -> None:
        if not self._paper:
            return
        force = bool(self._paper.ai_summary)
        self.ai_summary_requested.emit(self._paper.paper_id, force)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() <= 46:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)
