from __future__ import annotations

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from .. import AUTHOR_URL, REPO_URL, __app_name__, __author__, __version__
from .theme import build_app_icon, get_theme_palette


class AboutDialog(QDialog):
    """Displays author info, repository links, version, and open-source attributions."""

    open_manual_requested = Signal()
    check_update_requested = Signal()

    def __init__(self, parent=None, *, theme: str = "dark") -> None:
        super().__init__(parent)
        accent = get_theme_palette(theme)["accent"]
        self.setObjectName("SettingsDialog")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setWindowTitle(f"关于 {__app_name__} & 作者信息")
        self.resize(470, 360)
        self.setMinimumSize(430, 320)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)

        # Header with GoldenKitten icon + title + version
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

        sub_lbl = QLabel("Windows 桌面最新文献追踪小组件")
        sub_lbl.setObjectName("MutedLabel")
        title_col.addWidget(sub_lbl)
        header.addLayout(title_col, 1)
        layout.addLayout(header)

        div = QFrame()
        div.setObjectName("DividerLine")
        layout.addWidget(div)

        # Author & Project details
        info = QLabel(
            f"<p style='line-height:1.75; margin:0;'>"
            f"<b>作者：</b><a href='{AUTHOR_URL}' style='color:{accent}; text-decoration:none;'>{__author__}</a><br/>"
            f"<b>开源仓库：</b><a href='{REPO_URL}' style='color:{accent}; text-decoration:none;'>{REPO_URL}</a><br/>"
            f"<b>开源协议：</b>MIT License（欢迎 Star、提 Issue 与 PR 共同维护）<br/>"
            f"<b>核心数据：</b>arXiv / OpenAlex / PubMed / Crossref / 通用 RSS<br/>"
            f"<b>期刊指标：</b>内置 2.3 万刊离线库（JCR 2025 IF/分区 + 2026 新锐分区，致谢 lcpmgh/journal）"
            f"</p>"
        )
        info.setTextFormat(Qt.TextFormat.RichText)
        info.setOpenExternalLinks(True)
        info.setWordWrap(True)
        info.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        layout.addWidget(info)

        layout.addStretch(1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        manual_btn = QPushButton("📖 说明文档")
        manual_btn.setObjectName("SecondaryBtn")
        manual_btn.clicked.connect(self._on_manual)
        btn_row.addWidget(manual_btn)

        upd_btn = QPushButton("⬆️ 检查更新")
        upd_btn.setObjectName("SecondaryBtn")
        upd_btn.clicked.connect(self._on_check_update)
        btn_row.addWidget(upd_btn)

        repo_btn = QPushButton("🌐 GitHub 主页")
        repo_btn.setObjectName("SecondaryBtn")
        repo_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(REPO_URL)))
        btn_row.addWidget(repo_btn)

        btn_row.addStretch(1)

        close_btn = QPushButton("关闭")
        close_btn.setObjectName("PrimaryBtn")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def _on_manual(self) -> None:
        self.open_manual_requested.emit()

    def _on_check_update(self) -> None:
        self.accept()
        self.check_update_requested.emit()
