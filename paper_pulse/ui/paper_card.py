from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

from ..models import Paper, SOURCE_LABELS
from .theme import SOURCE_BADGE_STYLES, build_journal_badge_specs


class PaperCard(QFrame):
    clicked = Signal(str)
    star_toggled = Signal(str, bool)
    bibtex_requested = Signal(str)
    open_url_requested = Signal(str)
    open_pdf_requested = Signal(str)

    def __init__(
        self,
        paper: Paper,
        *,
        selected: bool = False,
        bilingual_titles: bool = True,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.paper = paper
        self.setObjectName("PaperCard")
        self.setProperty("selected", selected)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
        self.setMinimumWidth(0)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(11, 9, 11, 9)
        layout.setSpacing(5)

        # Row 1: status dot + source pills + date + citations + quick actions
        top_row = QHBoxLayout()
        top_row.setSpacing(5)

        if paper.is_new and not paper.is_read:
            new_badge = QLabel("NEW")
            new_badge.setStyleSheet(
                "background-color: #2563EB; color: #FFFFFF; font-size: 9.5px; "
                "font-weight: 700; padding: 1px 5px; border-radius: 5px;"
            )
            top_row.addWidget(new_badge)
        elif not paper.is_read:
            dot = QLabel("●")
            dot.setStyleSheet("color: #3B82F6; font-size: 9px;")
            top_row.addWidget(dot)

        for src in paper.sources[:3]:
            fg, bg = SOURCE_BADGE_STYLES.get(src, ("#94A3B8", "rgba(148,163,184,32)"))
            badge = QLabel(SOURCE_LABELS.get(src, src))
            badge.setStyleSheet(
                f"color: {fg}; background-color: {bg}; font-size: 10px; "
                "font-weight: 600; padding: 1px 6px; border-radius: 6px;"
            )
            top_row.addWidget(badge)

        if paper.published_date:
            date_lbl = QLabel(paper.published_date)
            date_lbl.setObjectName("CardMeta")
            top_row.addWidget(date_lbl)

        if paper.citation_count > 0:
            cite_lbl = QLabel(f"✦ {paper.citation_count}")
            cite_lbl.setStyleSheet(
                "color: #F59E0B; font-size: 10.5px; font-weight: 600;"
            )
            cite_lbl.setToolTip(f"引用次数: {paper.citation_count}")
            top_row.addWidget(cite_lbl)

        top_row.addStretch(1)

        # Quick action buttons
        self.star_btn = QPushButton("★" if paper.is_starred else "☆")
        self.star_btn.setObjectName("CardActionBtn")
        self.star_btn.setProperty("starred", paper.is_starred)
        self.star_btn.setToolTip("收藏 / 取消收藏")
        self.star_btn.clicked.connect(self._on_star_clicked)
        top_row.addWidget(self.star_btn)

        bib_btn = QPushButton("Bib")
        bib_btn.setObjectName("CardActionBtn")
        bib_btn.setToolTip("一键复制 BibTeX（适配 Zotero）")
        bib_btn.clicked.connect(lambda: self.bibtex_requested.emit(self.paper.paper_id))
        top_row.addWidget(bib_btn)

        if paper.pdf_url:
            pdf_btn = QPushButton("PDF")
            pdf_btn.setObjectName("CardActionBtn")
            pdf_btn.setToolTip("打开 PDF / 全文")
            pdf_btn.clicked.connect(lambda: self.open_pdf_requested.emit(self.paper.paper_id))
            top_row.addWidget(pdf_btn)

        open_btn = QPushButton("↗")
        open_btn.setObjectName("CardActionBtn")
        open_btn.setToolTip("浏览器打开原文页面")
        open_btn.clicked.connect(lambda: self.open_url_requested.emit(self.paper.paper_id))
        top_row.addWidget(open_btn)

        layout.addLayout(top_row)

        # Row 1.5: Journal IF / JCR / XinRui badges (only shown when journal matched)
        metric_specs = build_journal_badge_specs(paper)
        if metric_specs:
            metrics_row = QHBoxLayout()
            metrics_row.setSpacing(5)
            for label_text, fg, bg, tip in metric_specs:
                pill = QLabel(label_text)
                pill.setToolTip(tip)
                pill.setStyleSheet(
                    f"color: {fg}; background-color: {bg}; font-size: 10px; "
                    "font-weight: 700; padding: 1px 6px; border-radius: 6px;"
                )
                metrics_row.addWidget(pill)
            metrics_row.addStretch(1)
            layout.addLayout(metrics_row)

        # Row 2: Chinese Title on top (when bilingual), English Title underneath
        has_zh = bool(bilingual_titles and paper.title_zh and paper.title_zh != paper.title)
        if has_zh:
            self.title_zh_lbl = QLabel(paper.title_zh)
            self.title_zh_lbl.setObjectName("CardTitle")
            self.title_zh_lbl.setProperty("read", paper.is_read)
            self.title_zh_lbl.setWordWrap(True)
            self.title_zh_lbl.setMinimumWidth(0)
            layout.addWidget(self.title_zh_lbl)

        self.title_lbl = QLabel(paper.title)
        self.title_lbl.setObjectName("CardTitleZh" if has_zh else "CardTitle")
        self.title_lbl.setProperty("read", paper.is_read)
        self.title_lbl.setWordWrap(True)
        self.title_lbl.setMinimumWidth(0)
        layout.addWidget(self.title_lbl)

        # Row 3: Venue / Journal only (authors omitted for cleaner cards)
        if paper.venue:
            meta_lbl = QLabel(paper.venue)
            meta_lbl.setObjectName("CardMeta")
            meta_lbl.setWordWrap(True)
            meta_lbl.setMinimumWidth(0)
            layout.addWidget(meta_lbl)

        # Optional Row 4: AI cached badge
        if paper.ai_summary:
            ai_tag = QLabel("✨ 已生成 AI 中文速读")
            ai_tag.setStyleSheet(
                "color: #A78BFA; font-size: 10.5px; font-weight: 600;"
            )
            layout.addWidget(ai_tag)

    def _on_star_clicked(self) -> None:
        self.star_toggled.emit(self.paper.paper_id, not self.paper.is_starred)

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.paper.paper_id)
        super().mouseReleaseEvent(event)
