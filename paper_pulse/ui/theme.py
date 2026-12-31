from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)

_ICON_CACHE: dict[tuple[str, str], str] = {}


# ---------------------------------------------------------------------------
# Curated 5-Theme Design System
# ---------------------------------------------------------------------------
THEME_SPECS: tuple[dict[str, Any], ...] = (
    {
        "key": "light",
        "name": "极简浅色",
        "subtitle": "通透白玻璃",
        "is_dark": False,
        "preview_bg": "#EEF3FA",
        "preview_card": "#FFFFFF",
        "preview_accent": "#2563EB",
        "preview_text": "#0F172A",
        "palette": {
            "shell_bg": "rgba(247, 250, 254, 242)",
            "shell_border": "rgba(15, 23, 42, 32)",
            "surface": "rgba(255, 255, 255, 235)",
            "surface_hover": "rgba(241, 245, 252, 248)",
            "surface_selected": "rgba(219, 234, 254, 238)",
            "surface_unread": "rgba(255, 255, 255, 246)",
            "card_border": "rgba(15, 23, 42, 20)",
            "card_border_sel": "rgba(37, 99, 235, 195)",
            "text": "#0F172A",
            "text_zh": "#1E3A5F",
            "text_muted": "#52627A",
            "text_read": "#64748B",
            "input_bg": "rgba(255, 255, 255, 242)",
            "pill_bg": "rgba(15, 23, 42, 12)",
            "pill_hover": "rgba(15, 23, 42, 24)",
            "pill_active_bg": "#2563EB",
            "pill_active_fg": "#FFFFFF",
            "accent": "#2563EB",
            "accent_hover": "#1D4ED8",
            "accent_soft": "rgba(37, 99, 235, 24)",
            "ai_accent": "#7C3AED",
            "cite_accent": "#B45309",
            "star_accent": "#D97706",
            "divider": "rgba(15, 23, 42, 16)",
            "scroll_handle": "rgba(100, 116, 139, 92)",
            "scroll_hover": "rgba(71, 85, 105, 155)",
            "banner_bg": "rgba(37, 99, 235, 20)",
            "dialog_bg": "#F4F7FB",
            "dialog_pane": "#FFFFFF",
            "tooltip_bg": "#0F172A",
            "tooltip_fg": "#F8FAFC",
        },
    },
    {
        "key": "paper",
        "name": "护眼暖纸",
        "subtitle": "米白学术风",
        "is_dark": False,
        "preview_bg": "#F4EFE4",
        "preview_card": "#FFFDF8",
        "preview_accent": "#2B5B84",
        "preview_text": "#2A221B",
        "palette": {
            "shell_bg": "rgba(248, 243, 233, 246)",
            "shell_border": "rgba(102, 82, 58, 36)",
            "surface": "rgba(255, 253, 248, 238)",
            "surface_hover": "rgba(247, 241, 229, 248)",
            "surface_selected": "rgba(224, 235, 245, 238)",
            "surface_unread": "rgba(255, 254, 250, 248)",
            "card_border": "rgba(102, 82, 58, 24)",
            "card_border_sel": "rgba(43, 91, 132, 195)",
            "text": "#2A221B",
            "text_zh": "#3D3127",
            "text_muted": "#6E5E4F",
            "text_read": "#7E7062",
            "input_bg": "rgba(255, 253, 248, 245)",
            "pill_bg": "rgba(92, 74, 52, 14)",
            "pill_hover": "rgba(92, 74, 52, 26)",
            "pill_active_bg": "#2B5B84",
            "pill_active_fg": "#FFFDF8",
            "accent": "#2B5B84",
            "accent_hover": "#1F4566",
            "accent_soft": "rgba(43, 91, 132, 24)",
            "ai_accent": "#6D4C9F",
            "cite_accent": "#9A4A10",
            "star_accent": "#C26D18",
            "divider": "rgba(102, 82, 58, 20)",
            "scroll_handle": "rgba(138, 118, 94, 96)",
            "scroll_hover": "rgba(102, 82, 58, 158)",
            "banner_bg": "rgba(43, 91, 132, 20)",
            "dialog_bg": "#F5EFE3",
            "dialog_pane": "#FFFDF8",
            "tooltip_bg": "#2A221B",
            "tooltip_fg": "#FAF6EE",
        },
    },
    {
        "key": "cream",
        "name": "暖橘奶油",
        "subtitle": "温柔小猫橘",
        "is_dark": False,
        "preview_bg": "#FBF2E6",
        "preview_card": "#FFFBF5",
        "preview_accent": "#D97706",
        "preview_text": "#352417",
        "palette": {
            "shell_bg": "rgba(253, 246, 236, 245)",
            "shell_border": "rgba(146, 88, 34, 34)",
            "surface": "rgba(255, 252, 247, 238)",
            "surface_hover": "rgba(254, 243, 226, 248)",
            "surface_selected": "rgba(254, 233, 200, 236)",
            "surface_unread": "rgba(255, 253, 249, 248)",
            "card_border": "rgba(146, 88, 34, 22)",
            "card_border_sel": "rgba(217, 119, 6, 195)",
            "text": "#352417",
            "text_zh": "#573B24",
            "text_muted": "#7C5D43",
            "text_read": "#8E735B",
            "input_bg": "rgba(255, 252, 247, 245)",
            "pill_bg": "rgba(146, 88, 34, 14)",
            "pill_hover": "rgba(146, 88, 34, 26)",
            "pill_active_bg": "#D97706",
            "pill_active_fg": "#FFFFFF",
            "accent": "#D97706",
            "accent_hover": "#B45309",
            "accent_soft": "rgba(217, 119, 6, 26)",
            "ai_accent": "#8B3FA0",
            "cite_accent": "#B45309",
            "star_accent": "#D97706",
            "divider": "rgba(146, 88, 34, 18)",
            "scroll_handle": "rgba(168, 120, 74, 96)",
            "scroll_hover": "rgba(146, 88, 34, 158)",
            "banner_bg": "rgba(217, 119, 6, 22)",
            "dialog_bg": "#FBF3E8",
            "dialog_pane": "#FFFBF5",
            "tooltip_bg": "#352417",
            "tooltip_fg": "#FFFBF5",
        },
    },
    {
        "key": "sage",
        "name": "森系青绿",
        "subtitle": "莫兰迪护眼",
        "is_dark": False,
        "preview_bg": "#EAF2ED",
        "preview_card": "#F8FCF9",
        "preview_accent": "#2A7B62",
        "preview_text": "#182B24",
        "palette": {
            "shell_bg": "rgba(238, 245, 240, 245)",
            "shell_border": "rgba(38, 86, 68, 32)",
            "surface": "rgba(249, 253, 250, 238)",
            "surface_hover": "rgba(234, 244, 238, 248)",
            "surface_selected": "rgba(209, 236, 224, 238)",
            "surface_unread": "rgba(251, 254, 252, 248)",
            "card_border": "rgba(38, 86, 68, 22)",
            "card_border_sel": "rgba(42, 123, 98, 195)",
            "text": "#182B24",
            "text_zh": "#24473B",
            "text_muted": "#4F6B61",
            "text_read": "#678077",
            "input_bg": "rgba(250, 253, 251, 245)",
            "pill_bg": "rgba(38, 86, 68, 14)",
            "pill_hover": "rgba(38, 86, 68, 26)",
            "pill_active_bg": "#2A7B62",
            "pill_active_fg": "#FFFFFF",
            "accent": "#2A7B62",
            "accent_hover": "#1F634E",
            "accent_soft": "rgba(42, 123, 98, 24)",
            "ai_accent": "#6D4AA8",
            "cite_accent": "#B45309",
            "star_accent": "#D97706",
            "divider": "rgba(38, 86, 68, 18)",
            "scroll_handle": "rgba(86, 124, 110, 96)",
            "scroll_hover": "rgba(58, 96, 82, 158)",
            "banner_bg": "rgba(42, 123, 98, 22)",
            "dialog_bg": "#EDF4EF",
            "dialog_pane": "#F9FDFA",
            "tooltip_bg": "#182B24",
            "tooltip_fg": "#F0F7F3",
        },
    },
    {
        "key": "dark",
        "name": "深空夜幕",
        "subtitle": "暗黑蓝灰",
        "is_dark": True,
        "preview_bg": "#0D1321",
        "preview_card": "#182235",
        "preview_accent": "#4F8BFF",
        "preview_text": "#F1F5F9",
        "palette": {
            "shell_bg": "rgba(13, 19, 33, 238)",
            "shell_border": "rgba(148, 163, 184, 52)",
            "surface": "rgba(24, 34, 53, 214)",
            "surface_hover": "rgba(33, 45, 70, 235)",
            "surface_selected": "rgba(37, 65, 118, 222)",
            "surface_unread": "rgba(28, 39, 61, 226)",
            "card_border": "rgba(148, 163, 184, 36)",
            "card_border_sel": "rgba(96, 165, 250, 215)",
            "text": "#F1F5F9",
            "text_zh": "#CBD5E1",
            "text_muted": "#94A3B8",
            "text_read": "#7E90A8",
            "input_bg": "rgba(15, 23, 42, 205)",
            "pill_bg": "rgba(148, 163, 184, 28)",
            "pill_hover": "rgba(148, 163, 184, 48)",
            "pill_active_bg": "#4F8BFF",
            "pill_active_fg": "#FFFFFF",
            "accent": "#4F8BFF",
            "accent_hover": "#3B7AF5",
            "accent_soft": "rgba(79, 139, 255, 36)",
            "ai_accent": "#A78BFA",
            "cite_accent": "#FBBF24",
            "star_accent": "#F59E0B",
            "divider": "rgba(148, 163, 184, 30)",
            "scroll_handle": "rgba(148, 163, 184, 80)",
            "scroll_hover": "rgba(148, 163, 184, 145)",
            "banner_bg": "rgba(79, 139, 255, 34)",
            "dialog_bg": "#0F172A",
            "dialog_pane": "#162033",
            "tooltip_bg": "#1E293B",
            "tooltip_fg": "#F8FAFC",
        },
    },
)

_THEME_BY_KEY: dict[str, dict[str, Any]] = {spec["key"]: spec for spec in THEME_SPECS}


def get_theme_spec(theme: str | None) -> dict[str, Any]:
    """Return theme specification dictionary, falling back cleanly to 'dark'."""
    key = (theme or "dark").strip().lower()
    return _THEME_BY_KEY.get(key, _THEME_BY_KEY["dark"])


def get_theme_palette(theme: str | None) -> dict[str, str]:
    return get_theme_spec(theme)["palette"]


def is_dark_theme(theme: str | None) -> bool:
    return bool(get_theme_spec(theme)["is_dark"])


def _data_asset_path(filename: str) -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundled = Path(sys._MEIPASS) / "paper_pulse" / "data" / filename  # type: ignore[attr-defined]
        if bundled.exists():
            return bundled
    return Path(__file__).resolve().parent.parent / "data" / filename


def _ensure_ui_icon(kind: str, color_hex: str) -> str:
    """Generate crisp anti-aliased UI PNG icons (chevrons / checkmark) without QtSvg."""
    key = (kind, color_hex)
    cached = _ICON_CACHE.get(key)
    if cached and Path(cached).exists():
        return cached
    if QGuiApplication.instance() is None:
        return ""
    try:
        out_dir = Path(tempfile.gettempdir()) / "paper_pulse_ui_icons"
        out_dir.mkdir(parents=True, exist_ok=True)
        safe_color = color_hex.lstrip("#").lower()
        out_path = out_dir / f"ui_{kind}_{safe_color}_v2.png"
        if not out_path.exists():
            pm = QPixmap(24, 24)
            pm.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pm)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            pen = QPen(QColor(color_hex), 2.5 if kind == "check" else 2.3)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            path = QPainterPath()
            if kind == "up":
                path.moveTo(5.5, 15.0)
                path.lineTo(12.0, 8.5)
                path.lineTo(18.5, 15.0)
            elif kind == "check":
                path.moveTo(5.0, 12.5)
                path.lineTo(10.0, 17.5)
                path.lineTo(19.0, 7.0)
            else:
                path.moveTo(5.5, 9.0)
                path.lineTo(12.0, 15.5)
                path.lineTo(18.5, 9.0)
            painter.drawPath(path)
            painter.end()
            pm.save(str(out_path), "PNG")
        posix_path = out_path.as_posix()
        _ICON_CACHE[key] = posix_path
        return posix_path
    except Exception:
        return ""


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

    pen = QPen(QColor(255, 255, 255, 235), max(2.0, size * 0.065))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)

    s = size / 64.0
    painter.drawLine(QPointF(18 * s, 21 * s), QPointF(46 * s, 21 * s))
    painter.drawLine(QPointF(18 * s, 30 * s), QPointF(37 * s, 30 * s))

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
    p = get_theme_palette(theme)

    down_arrow = _ensure_ui_icon("down", p["text_muted"])
    up_arrow = _ensure_ui_icon("up", p["text_muted"])
    check_icon = _ensure_ui_icon("check", "#FFFFFF")

    combo_arrow_css = (
        f'image: url("{down_arrow}"); width: 12px; height: 12px;'
        if down_arrow
        else "width: 0px; height: 0px;"
    )
    spin_up_css = (
        f'image: url("{up_arrow}"); width: 10px; height: 10px;'
        if up_arrow
        else "width: 0px; height: 0px;"
    )
    spin_down_css = (
        f'image: url("{down_arrow}"); width: 10px; height: 10px;'
        if down_arrow
        else "width: 0px; height: 0px;"
    )
    check_img_css = f'image: url("{check_icon}");' if check_icon else ""

    return f"""
    * {{
        font-family: "Segoe UI", "Microsoft YaHei UI", "PingFang SC", sans-serif;
    }}

    QToolTip {{
        background-color: {p["tooltip_bg"]};
        color: {p["tooltip_fg"]};
        border: 1px solid {p["shell_border"]};
        border-radius: 6px;
        padding: 4px 8px;
        font-size: 11.5px;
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
        font-size: 14.5px;
        font-weight: 700;
        color: {p["text"]};
        letter-spacing: 0.2px;
    }}

    QLabel#UnreadBadge {{
        background-color: {p["accent"]};
        color: {p["pill_active_fg"]};
        font-size: 10.5px;
        font-weight: 700;
        padding: 2px 8px;
        border-radius: 9px;
    }}

    QLabel#MutedLabel {{
        color: {p["text_muted"]};
        font-size: 11.5px;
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
        background-color: {p["accent_soft"]};
        color: {p["accent"]};
    }}

    QPushButton#PillBtn {{
        background-color: {p["pill_bg"]};
        color: {p["text_muted"]};
        border: 1px solid transparent;
        border-radius: 13px;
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
        color: {p["pill_active_fg"]};
        border: none;
        border-radius: 8px;
        padding: 6px 13px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton#PrimaryBtn:hover {{
        background-color: {p["accent_hover"]};
    }}
    QPushButton#PrimaryBtn:disabled {{
        background-color: {p["pill_bg"]};
        color: {p["text_muted"]};
    }}

    QPushButton#SecondaryBtn {{
        background-color: {p["pill_bg"]};
        color: {p["text"]};
        border: 1px solid {p["card_border"]};
        border-radius: 8px;
        padding: 5px 11px;
        font-size: 12px;
        font-weight: 500;
    }}
    QPushButton#SecondaryBtn:hover {{
        background-color: {p["pill_hover"]};
        border: 1px solid {p["card_border_sel"]};
    }}
    QPushButton#SecondaryBtn:disabled {{
        color: {p["text_muted"]};
        background-color: transparent;
        border: 1px solid {p["divider"]};
    }}

    QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox {{
        background-color: {p["input_bg"]};
        color: {p["text"]};
        border: 1px solid {p["card_border"]};
        border-radius: 9px;
        padding: 5px 10px;
        font-size: 12px;
        selection-background-color: {p["accent"]};
        selection-color: {p["pill_active_fg"]};
    }}
    QLineEdit#SearchInput {{
        border-radius: 10px;
        padding: 6px 11px;
    }}
    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {{
        border: 1.5px solid {p["accent"]};
    }}
    QComboBox {{
        padding: 4px 26px 4px 10px;
    }}
    QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: top right;
        width: 24px;
        border: none;
    }}
    QComboBox::down-arrow {{
        {combo_arrow_css}
    }}
    QSpinBox::up-button, QSpinBox::down-button {{
        subcontrol-origin: border;
        width: 20px;
        border: none;
        background-color: transparent;
    }}
    QSpinBox::up-button {{
        subcontrol-position: top right;
        border-top-right-radius: 7px;
    }}
    QSpinBox::down-button {{
        subcontrol-position: bottom right;
        border-bottom-right-radius: 7px;
    }}
    QSpinBox::up-button:hover, QSpinBox::down-button:hover {{
        background-color: {p["pill_hover"]};
    }}
    QSpinBox::up-arrow {{
        {spin_up_css}
    }}
    QSpinBox::down-arrow {{
        {spin_down_css}
    }}
    QComboBox QAbstractItemView {{
        background-color: {p["dialog_pane"]};
        color: {p["text"]};
        border: 1px solid {p["card_border"]};
        border-radius: 8px;
        padding: 4px;
        selection-background-color: {p["accent"]};
        selection-color: {p["pill_active_fg"]};
        outline: 0;
    }}

    QFrame#PaperCard {{
        background-color: {p["surface"]};
        border: 1px solid {p["card_border"]};
        border-radius: 13px;
    }}
    QFrame#PaperCard[unread="true"] {{
        background-color: {p["surface_unread"]};
    }}
    QFrame#PaperCard:hover {{
        background-color: {p["surface_hover"]};
        border: 1px solid {p["card_border_sel"]};
    }}
    QFrame#PaperCard[selected="true"] {{
        background-color: {p["surface_selected"]};
        border: 1.5px solid {p["card_border_sel"]};
    }}

    QLabel#CardTitle {{
        color: {p["text"]};
        font-size: 13.5px;
        font-weight: 700;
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
        padding: 2px 6px;
        font-size: 11px;
        font-weight: 600;
    }}
    QPushButton#CardActionBtn:hover {{
        background-color: {p["pill_hover"]};
        color: {p["text"]};
    }}
    QPushButton#CardActionBtn[starred="true"] {{
        color: {p["star_accent"]};
    }}

    QFrame#SearchBanner {{
        background-color: {p["banner_bg"]};
        border: 1px solid {p["card_border_sel"]};
        border-radius: 10px;
    }}

    QFrame#AbstractBox, QFrame#AIBox {{
        background-color: {p["surface"]};
        border: 1px solid {p["card_border"]};
        border-radius: 12px;
    }}

    QTextBrowser {{
        background: transparent;
        color: {p["text"]};
        border: none;
        font-size: 13px;
        selection-background-color: {p["accent"]};
        selection-color: {p["pill_active_fg"]};
    }}

    QTabWidget::pane {{
        border: 1px solid {p["card_border"]};
        border-radius: 12px;
        background-color: {p["dialog_pane"]};
        padding: 10px;
    }}
    QTabBar::tab {{
        background-color: {p["pill_bg"]};
        color: {p["text_muted"]};
        padding: 7px 15px;
        margin-right: 5px;
        border-top-left-radius: 9px;
        border-top-right-radius: 9px;
        font-size: 12px;
        font-weight: 600;
    }}
    QTabBar::tab:hover:!selected {{
        background-color: {p["pill_hover"]};
        color: {p["text"]};
    }}
    QTabBar::tab:selected {{
        background-color: {p["accent"]};
        color: {p["pill_active_fg"]};
    }}

    QListWidget {{
        background-color: {p["input_bg"]};
        color: {p["text"]};
        border: 1px solid {p["card_border"]};
        border-radius: 10px;
        padding: 5px;
        font-size: 12px;
        outline: 0;
    }}
    QListWidget::item {{
        padding: 7px 10px;
        border-radius: 7px;
        margin-bottom: 2px;
    }}
    QListWidget::item:hover:!selected {{
        background-color: {p["pill_bg"]};
    }}
    QListWidget::item:selected {{
        background-color: {p["accent"]};
        color: {p["pill_active_fg"]};
        font-weight: 600;
    }}

    QCheckBox {{
        color: {p["text"]};
        spacing: 7px;
        font-size: 12px;
    }}
    QCheckBox::indicator {{
        width: 15px;
        height: 15px;
        border-radius: 4px;
        border: 1.5px solid {p["text_muted"]};
        background-color: {p["input_bg"]};
    }}
    QCheckBox::indicator:hover {{
        border: 1.5px solid {p["accent"]};
    }}
    QCheckBox::indicator:checked {{
        background-color: {p["accent"]};
        border: 1.5px solid {p["accent"]};
        {check_img_css}
    }}

    QSlider {{
        min-height: 22px;
    }}
    QSlider::groove:horizontal {{
        height: 5px;
        border-radius: 2px;
        background-color: {p["pill_hover"]};
    }}
    QSlider::sub-page:horizontal {{
        height: 5px;
        border-radius: 2px;
        background-color: {p["accent"]};
    }}
    QSlider::handle:horizontal {{
        background-color: {p["dialog_pane"]};
        border: 2px solid {p["accent"]};
        width: 14px;
        height: 14px;
        margin: -6px 0;
        border-radius: 7px;
    }}
    QSlider::handle:horizontal:hover {{
        background-color: {p["accent"]};
    }}

    QProgressBar {{
        background-color: {p["pill_bg"]};
        border: 1px solid {p["card_border"]};
        border-radius: 6px;
        text-align: center;
        color: {p["text"]};
        font-size: 11px;
        min-height: 14px;
    }}
    QProgressBar::chunk {{
        background-color: {p["accent"]};
        border-radius: 5px;
    }}

    QFrame#ThemeCard {{
        background-color: {p["input_bg"]};
        border: 1.5px solid {p["card_border"]};
        border-radius: 10px;
    }}
    QFrame#ThemeCard:hover {{
        border: 1.5px solid {p["card_border_sel"]};
        background-color: {p["surface_hover"]};
    }}
    QFrame#ThemeCard[selected="true"] {{
        border: 2px solid {p["accent"]};
        background-color: {p["accent_soft"]};
    }}

    QFrame#SettingsSection {{
        background-color: {p["dialog_bg"]};
        border: 1px solid {p["card_border"]};
        border-radius: 12px;
    }}

    QLabel#SectionTitle {{
        color: {p["text"]};
        font-size: 12.5px;
        font-weight: 700;
    }}

    QFrame#CandidateBox {{
        background-color: {p["dialog_bg"]};
        border: 1px solid {p["card_border"]};
        border-radius: 10px;
    }}

    QPushButton#CandidateChip {{
        background-color: {p["input_bg"]};
        color: {p["text"]};
        border: 1px solid {p["card_border"]};
        border-radius: 8px;
        padding: 4px 12px;
        font-size: 11.5px;
        font-weight: 600;
    }}
    QPushButton#CandidateChip:hover {{
        background-color: {p["surface_hover"]};
        border: 1px solid {p["card_border_sel"]};
    }}
    QPushButton#CandidateChip:checked {{
        background-color: {p["accent_soft"]};
        color: {p["accent"]};
        border: 1.5px solid {p["accent"]};
        font-weight: 600;
    }}
    QPushButton#CandidateChip:disabled {{
        color: {p["text_muted"]};
        background-color: transparent;
    }}

    QMenu {{
        background-color: {p["dialog_pane"]};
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
        color: {p["pill_active_fg"]};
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


# ---------------------------------------------------------------------------
# Theme-Adaptive Semantic Badges (Dark vs Light / Tinted Ink Contrast)
# ---------------------------------------------------------------------------
SOURCE_BADGE_STYLES: dict[str, tuple[str, str]] = {
    "arxiv": ("#FCA5A5", "rgba(239, 68, 68, 42)"),
    "openalex": ("#93C5FD", "rgba(59, 130, 246, 42)"),
    "pubmed": ("#6EE7B7", "rgba(16, 185, 129, 42)"),
    "crossref": ("#5EEAD4", "rgba(20, 184, 166, 42)"),
    "rss": ("#FDBA74", "rgba(249, 115, 22, 42)"),
}

SOURCE_BADGE_STYLES_LIGHT: dict[str, tuple[str, str]] = {
    "arxiv": ("#B91C1C", "rgba(220, 38, 38, 22)"),
    "openalex": ("#1D4ED8", "rgba(37, 99, 235, 22)"),
    "pubmed": ("#047857", "rgba(5, 150, 105, 22)"),
    "crossref": ("#0F766E", "rgba(13, 148, 136, 22)"),
    "rss": ("#C2410C", "rgba(234, 88, 12, 22)"),
}

JCR_BADGE_STYLES: dict[str, tuple[str, str]] = {
    "Q1": ("#6EE7B7", "rgba(16, 185, 129, 40)"),
    "Q2": ("#93C5FD", "rgba(59, 130, 246, 40)"),
    "Q3": ("#FCD34D", "rgba(245, 158, 11, 36)"),
    "Q4": ("#CBD5E1", "rgba(148, 163, 184, 34)"),
}

JCR_BADGE_STYLES_LIGHT: dict[str, tuple[str, str]] = {
    "Q1": ("#047857", "rgba(5, 150, 105, 24)"),
    "Q2": ("#1D4ED8", "rgba(37, 99, 235, 22)"),
    "Q3": ("#B45309", "rgba(217, 119, 6, 22)"),
    "Q4": ("#475569", "rgba(100, 116, 139, 22)"),
}

XR_BADGE_STYLES: dict[str, tuple[str, str]] = {
    "1区": ("#D8B4FE", "rgba(168, 85, 247, 42)"),
    "2区": ("#A5B4FC", "rgba(99, 102, 241, 40)"),
    "3区": ("#7DD3FC", "rgba(14, 165, 233, 36)"),
    "4区": ("#CBD5E1", "rgba(148, 163, 184, 34)"),
    "Under Review": ("#FCA5A5", "rgba(239, 68, 68, 44)"),
}

XR_BADGE_STYLES_LIGHT: dict[str, tuple[str, str]] = {
    "1区": ("#7E22CE", "rgba(147, 51, 234, 22)"),
    "2区": ("#4338CA", "rgba(79, 70, 229, 22)"),
    "3区": ("#0369A1", "rgba(2, 132, 199, 22)"),
    "4区": ("#475569", "rgba(100, 116, 139, 22)"),
    "Under Review": ("#B91C1C", "rgba(220, 38, 38, 26)"),
}


def get_source_badge_style(source: str, theme: str = "dark") -> tuple[str, str]:
    """Return theme-adaptive (fg, bg) colors for a source pill."""
    if is_dark_theme(theme):
        return SOURCE_BADGE_STYLES.get(source, ("#CBD5E1", "rgba(148,163,184,34)"))
    return SOURCE_BADGE_STYLES_LIGHT.get(source, ("#475569", "rgba(100,116,139,22)"))


def build_journal_badge_specs(paper, *, theme: str = "dark") -> list[tuple[str, str, str, str]]:
    """Return theme-adaptive (text, fg, bg, tooltip) badges for IF, JCR, and XinRui rank."""
    dark = is_dark_theme(theme)
    specs: list[tuple[str, str, str, str]] = []
    if paper.impact_factor:
        fg, bg = ("#FCD34D", "rgba(245, 158, 11, 38)") if dark else ("#B45309", "rgba(217, 119, 6, 26)")
        specs.append(
            (
                f"IF {paper.impact_factor}",
                fg,
                bg,
                f"影响因子 (JCR 2025): {paper.impact_factor}",
            )
        )
    if paper.jcr_quartile:
        q = paper.jcr_quartile.upper()
        table = JCR_BADGE_STYLES if dark else JCR_BADGE_STYLES_LIGHT
        fallback = ("#CBD5E1", "rgba(148, 163, 184, 34)") if dark else ("#475569", "rgba(100, 116, 139, 22)")
        fg, bg = table.get(q, fallback)
        specs.append((f"JCR {q}", fg, bg, f"JCR 分区: {q}"))
    if paper.xr_rank:
        rank = paper.xr_rank
        table = XR_BADGE_STYLES if dark else XR_BADGE_STYLES_LIGHT
        fallback = ("#D8B4FE", "rgba(168, 85, 247, 36)") if dark else ("#7E22CE", "rgba(147, 51, 234, 22)")
        fg, bg = table.get(rank, fallback)
        label = "新锐预警" if rank == "Under Review" else f"新锐{rank}"
        cat_tip = f"（{paper.xr_category}）" if paper.xr_category else ""
        specs.append((label, fg, bg, f"2026 新锐期刊分区: {rank}{cat_tip}"))
    return specs
