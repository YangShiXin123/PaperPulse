from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap


def _data_asset_path(filename: str) -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundled = Path(sys._MEIPASS) / "paper_pulse" / "data" / filename  # type: ignore[attr-defined]
        if bundled.exists():
            return bundled
    return Path(__file__).resolve().parent.parent / "data" / filename


def build_app_icon(size: int = 64) -> QIcon:
    """Load the custom PaperPulse app icon (with PNG & procedural fallbacks)."""
    for fname in ("paper_pulse.ico", "paper_pulse.png"):
        asset = _data_asset_path(fname)
        if asset.exists():
            icon = QIcon(str(asset))
            if not icon.isNull():
                return icon

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    rect = QRectF(3, 3, size - 6, size - 6)
    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0.0, QColor("#3B82F6"))
    grad.setColorAt(0.55, QColor("#6366F1"))
    grad.setColorAt(1.0, QColor("#14B8A6"))

    bg_path = QPainterPath()
    bg_path.addRoundedRect(rect, size * 0.24, size * 0.24)
    painter.fillPath(bg_path, grad)

    # Stylized document card + pulse wave
    pen = QPen(QColor(255, 255, 255, 235), max(2.0, size * 0.065))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)

    s = size / 64.0
    # Top 2 text lines representing a paper
    painter.drawLine(QPointF(18 * s, 21 * s), QPointF(46 * s, 21 * s))
    painter.drawLine(QPointF(18 * s, 30 * s), QPointF(37 * s, 30 * s))

    # Bottom pulse line representing latest updates
    pulse = QPainterPath()
    pulse.moveTo(15 * s, 43 * s)
    pulse.lineTo(24 * s, 43 * s)
    pulse.lineTo(29 * s, 35 * s)
    pulse.lineTo(35 * s, 49 * s)
    pulse.lineTo(40 * s, 41 * s)
    pulse.lineTo(49 * s, 41 * s)
    painter.drawPath(pulse)

    painter.end()
    return QIcon(pixmap)


def build_stylesheet(theme: str = "dark") -> str:
    if theme == "light":
        p = {
            "shell_bg": "rgba(248, 250, 253, 240)",
            "shell_border": "rgba(15, 23, 42, 30)",
            "surface": "rgba(255, 255, 255, 210)",
            "surface_hover": "rgba(241, 245, 249, 245)",
            "surface_selected": "rgba(219, 234, 254, 225)",
            "card_border": "rgba(15, 23, 42, 22)",
            "card_border_sel": "rgba(59, 130, 246, 180)",
            "text": "#0F172A",
            "text_zh": "#1E3A5F",
            "text_muted": "#475569",
            "text_read": "#64748B",
            "input_bg": "rgba(255, 255, 255, 225)",
            "pill_bg": "rgba(15, 23, 42, 14)",
            "pill_hover": "rgba(15, 23, 42, 26)",
            "pill_active_bg": "#2563EB",
            "pill_active_fg": "#FFFFFF",
            "accent": "#2563EB",
            "accent_hover": "#1D4ED8",
            "divider": "rgba(15, 23, 42, 18)",
            "scroll_handle": "rgba(100, 116, 139, 100)",
            "scroll_hover": "rgba(71, 85, 105, 160)",
            "banner_bg": "rgba(37, 99, 235, 24)",
            "dialog_bg": "#F8FAFC",
        }
    else:
        p = {
            "shell_bg": "rgba(15, 20, 32, 232)",
            "shell_border": "rgba(148, 163, 184, 48)",
            "surface": "rgba(26, 34, 52, 205)",
            "surface_hover": "rgba(35, 46, 70, 228)",
            "surface_selected": "rgba(37, 65, 118, 215)",
            "card_border": "rgba(148, 163, 184, 34)",
            "card_border_sel": "rgba(96, 165, 250, 210)",
            "text": "#F1F5F9",
            "text_zh": "#CBD5E1",
            "text_muted": "#94A3B8",
            "text_read": "#8494AB",
            "input_bg": "rgba(15, 23, 42, 195)",
            "pill_bg": "rgba(148, 163, 184, 28)",
            "pill_hover": "rgba(148, 163, 184, 48)",
            "pill_active_bg": "#3B82F6",
            "pill_active_fg": "#FFFFFF",
            "accent": "#3B82F6",
            "accent_hover": "#2563EB",
            "divider": "rgba(148, 163, 184, 30)",
            "scroll_handle": "rgba(148, 163, 184, 78)",
            "scroll_hover": "rgba(148, 163, 184, 140)",
            "banner_bg": "rgba(59, 130, 246, 36)",
            "dialog_bg": "#111827",
        }

    return f"""
    * {{
        font-family: "Segoe UI", "Microsoft YaHei UI", "PingFang SC", sans-serif;
    }}

    QFrame#WidgetShell, QFrame#DetailShell {{
        background-color: {p["shell_bg"]};
        border: 1px solid {p["shell_border"]};
        border-radius: 16px;
    }}

    QDialog#SettingsDialog {{
        background-color: {p["dialog_bg"]};
        color: {p["text"]};
    }}

    QLabel {{
        color: {p["text"]};
        background: transparent;
    }}

    QLabel#TitleBrand {{
        font-size: 14px;
        font-weight: 700;
        color: {p["text"]};
    }}

    QLabel#UnreadBadge {{
        background-color: {p["accent"]};
        color: #FFFFFF;
        font-size: 11px;
        font-weight: 600;
        padding: 1px 7px;
        border-radius: 9px;
    }}

    QLabel#MutedLabel {{
        color: {p["text_muted"]};
        font-size: 11px;
    }}

    QFrame#DividerLine {{
        background-color: {p["divider"]};
        max-height: 1px;
        min-height: 1px;
    }}

    QPushButton#IconBtn {{
        background-color: transparent;
        color: {p["text_muted"]};
        border: none;
        border-radius: 7px;
        padding: 3px 6px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton#IconBtn:hover {{
        background-color: {p["pill_hover"]};
        color: {p["text"]};
    }}
    QPushButton#IconBtn:checked {{
        background-color: {p["banner_bg"]};
        color: {p["accent"]};
    }}

    QPushButton#PillBtn {{
        background-color: {p["pill_bg"]};
        color: {p["text_muted"]};
        border: 1px solid transparent;
        border-radius: 12px;
        padding: 4px 11px;
        font-size: 11.5px;
        font-weight: 500;
    }}
    QPushButton#PillBtn:hover {{
        background-color: {p["pill_hover"]};
        color: {p["text"]};
    }}
    QPushButton#PillBtn:checked {{
        background-color: {p["pill_active_bg"]};
        color: {p["pill_active_fg"]};
        font-weight: 600;
    }}

    QPushButton#PrimaryBtn {{
        background-color: {p["accent"]};
        color: #FFFFFF;
        border: none;
        border-radius: 8px;
        padding: 5px 12px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton#PrimaryBtn:hover {{
        background-color: {p["accent_hover"]};
    }}
    QPushButton#PrimaryBtn:disabled {{
        opacity: 0.5;
    }}

    QPushButton#SecondaryBtn {{
        background-color: {p["pill_bg"]};
        color: {p["text"]};
        border: 1px solid {p["card_border"]};
        border-radius: 8px;
        padding: 5px 10px;
        font-size: 12px;
    }}
    QPushButton#SecondaryBtn:hover {{
        background-color: {p["pill_hover"]};
    }}

    QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox {{
        background-color: {p["input_bg"]};
        color: {p["text"]};
        border: 1px solid {p["card_border"]};
        border-radius: 8px;
        padding: 5px 9px;
        font-size: 12px;
        selection-background-color: {p["accent"]};
    }}
    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {{
        border: 1px solid {p["accent"]};
    }}
    QComboBox {{
        padding: 3px 8px;
    }}
    QComboBox::drop-down {{
        border: none;
        width: 20px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {p["dialog_bg"]};
        color: {p["text"]};
        border: 1px solid {p["card_border"]};
        selection-background-color: {p["accent"]};
        selection-color: #FFFFFF;
    }}

    QFrame#PaperCard {{
        background-color: {p["surface"]};
        border: 1px solid {p["card_border"]};
        border-radius: 12px;
    }}
    QFrame#PaperCard:hover {{
        background-color: {p["surface_hover"]};
        border: 1px solid {p["card_border_sel"]};
    }}
    QFrame#PaperCard[selected="true"] {{
        background-color: {p["surface_selected"]};
        border: 1px solid {p["card_border_sel"]};
    }}

    QLabel#CardTitle {{
        color: {p["text"]};
        font-size: 13px;
        font-weight: 600;
    }}
    QLabel#CardTitle[read="true"] {{
        color: {p["text_read"]};
        font-weight: 500;
    }}

    QLabel#CardTitleZh {{
        color: {p["text_zh"]};
        font-size: 12px;
        font-weight: 500;
    }}
    QLabel#CardTitleZh[read="true"] {{
        color: {p["text_muted"]};
    }}

    QLabel#CardMeta {{
        color: {p["text_muted"]};
        font-size: 11px;
    }}

    QPushButton#CardActionBtn {{
        background-color: transparent;
        color: {p["text_muted"]};
        border: none;
        border-radius: 6px;
        padding: 2px 5px;
        font-size: 11px;
        font-weight: 600;
    }}
    QPushButton#CardActionBtn:hover {{
        background-color: {p["pill_hover"]};
        color: {p["text"]};
    }}
    QPushButton#CardActionBtn[starred="true"] {{
        color: #F59E0B;
    }}

    QFrame#SearchBanner {{
        background-color: {p["banner_bg"]};
        border: 1px solid {p["card_border_sel"]};
        border-radius: 9px;
    }}

    QFrame#AbstractBox, QFrame#AIBox {{
        background-color: {p["surface"]};
        border: 1px solid {p["card_border"]};
        border-radius: 10px;
    }}

    QTextBrowser {{
        background: transparent;
        color: {p["text"]};
        border: none;
        font-size: 12.5px;
    }}

    QTabWidget::pane {{
        border: 1px solid {p["card_border"]};
        border-radius: 10px;
        background-color: {p["surface"]};
        padding: 8px;
    }}
    QTabBar::tab {{
        background-color: {p["pill_bg"]};
        color: {p["text_muted"]};
        padding: 6px 14px;
        margin-right: 4px;
        border-top-left-radius: 8px;
        border-top-right-radius: 8px;
        font-size: 12px;
        font-weight: 600;
    }}
    QTabBar::tab:selected {{
        background-color: {p["accent"]};
        color: #FFFFFF;
    }}

    QListWidget {{
        background-color: {p["input_bg"]};
        color: {p["text"]};
        border: 1px solid {p["card_border"]};
        border-radius: 8px;
        padding: 4px;
        font-size: 12px;
    }}
    QListWidget::item {{
        padding: 6px 8px;
        border-radius: 6px;
    }}
    QListWidget::item:selected {{
        background-color: {p["accent"]};
        color: #FFFFFF;
    }}

    QCheckBox {{
        color: {p["text"]};
        spacing: 6px;
        font-size: 12px;
    }}

    QMenu {{
        background-color: {p["dialog_bg"]};
        color: {p["text"]};
        border: 1px solid {p["shell_border"]};
        border-radius: 10px;
        padding: 5px;
        font-size: 12.5px;
    }}
    QMenu::item {{
        padding: 7px 16px;
        border-radius: 6px;
    }}
    QMenu::item:selected {{
        background-color: {p["accent"]};
        color: #FFFFFF;
    }}
    QMenu::separator {{
        height: 1px;
        background-color: {p["divider"]};
        margin: 4px 8px;
    }}

    QScrollArea {{
        background: transparent;
        border: none;
    }}
    QScrollArea > QWidget > QWidget {{
        background: transparent;
    }}

    QScrollBar:vertical {{
        background: transparent;
        width: 7px;
        margin: 2px 1px 2px 1px;
    }}
    QScrollBar::handle:vertical {{
        background: {p["scroll_handle"]};
        border-radius: 3px;
        min-height: 28px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {p["scroll_hover"]};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
    }}

    QScrollBar:horizontal {{
        background: transparent;
        height: 4px;
        margin: 0px 2px 0px 2px;
    }}
    QScrollBar::handle:horizontal {{
        background: {p["scroll_handle"]};
        border-radius: 2px;
        min-width: 28px;
    }}
    QScrollBar::handle:horizontal:hover {{
        background: {p["scroll_hover"]};
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
        width: 0px;
    }}
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
        background: transparent;
    }}
    """


SOURCE_BADGE_STYLES: dict[str, tuple[str, str]] = {
    "arxiv": ("#F87171", "rgba(239, 68, 68, 36)"),
    "openalex": ("#60A5FA", "rgba(59, 130, 246, 36)"),
    "pubmed": ("#34D399", "rgba(16, 185, 129, 36)"),
    "crossref": ("#2DD4BF", "rgba(20, 184, 166, 36)"),
    "rss": ("#FB923C", "rgba(249, 115, 22, 36)"),
}

JCR_BADGE_STYLES: dict[str, tuple[str, str]] = {
    "Q1": ("#34D399", "rgba(16, 185, 129, 36)"),
    "Q2": ("#60A5FA", "rgba(59, 130, 246, 36)"),
    "Q3": ("#FBBF24", "rgba(245, 158, 11, 32)"),
    "Q4": ("#94A3B8", "rgba(148, 163, 184, 32)"),
}

XR_BADGE_STYLES: dict[str, tuple[str, str]] = {
    "1区": ("#C084FC", "rgba(168, 85, 247, 38)"),
    "2区": ("#818CF8", "rgba(99, 102, 241, 36)"),
    "3区": ("#38BDF8", "rgba(14, 165, 233, 34)"),
    "4区": ("#94A3B8", "rgba(148, 163, 184, 32)"),
    "Under Review": ("#F87171", "rgba(239, 68, 68, 42)"),
}


def build_journal_badge_specs(paper) -> list[tuple[str, str, str, str]]:
    """Return list of (text, fg, bg, tooltip) badges for journal IF, JCR, and XinRui rank."""
    specs: list[tuple[str, str, str, str]] = []
    if paper.impact_factor:
        specs.append(
            (
                f"IF {paper.impact_factor}",
                "#FBBF24",
                "rgba(245, 158, 11, 34)",
                f"影响因子 (JCR 2025): {paper.impact_factor}",
            )
        )
    if paper.jcr_quartile:
        q = paper.jcr_quartile.upper()
        fg, bg = JCR_BADGE_STYLES.get(q, ("#94A3B8", "rgba(148, 163, 184, 32)"))
        specs.append((f"JCR {q}", fg, bg, f"JCR 分区: {q}"))
    if paper.xr_rank:
        rank = paper.xr_rank
        fg, bg = XR_BADGE_STYLES.get(rank, ("#C084FC", "rgba(168, 85, 247, 34)"))
        label = "新锐预警" if rank == "Under Review" else f"新锐{rank}"
        cat_tip = f"（{paper.xr_category}）" if paper.xr_category else ""
        specs.append((label, fg, bg, f"2026 新锐期刊分区: {rank}{cat_tip}"))
    return specs
