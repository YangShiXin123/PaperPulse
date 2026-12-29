from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from .. import __version__
from ..updater import (
    ReleaseInfo,
    check_latest_release,
    download_installer,
    launch_installer_update,
)


class UpdateCheckWorker(QThread):
    """Background worker checking GitHub Releases for a newer PaperPulse version."""

    finished_check = Signal(object, str, bool)  # ReleaseInfo | None, error, silent

    def __init__(self, *, silent: bool = True, parent=None) -> None:
        super().__init__(parent)
        self._silent = silent

    def run(self) -> None:
        try:
            info = check_latest_release(current_version=__version__)
            self.finished_check.emit(info, "", self._silent)
        except Exception as exc:  # noqa: BLE001
            self.finished_check.emit(None, str(exc), self._silent)


class UpdateDownloadWorker(QThread):
    """Background streaming installer downloader with progress and cancel support."""

    progress = Signal(int, int)
    finished_ok = Signal(str)
    finished_err = Signal(str)

    def __init__(self, release: ReleaseInfo, parent=None) -> None:
        super().__init__(parent)
        self._release = release
        self._cancelled = False

    def request_cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        try:
            path = download_installer(
                self._release.installer_url,
                self._release.installer_name or f"PaperPulse-Setup-{self._release.version}.exe",
                progress_cb=lambda d, t: self.progress.emit(d, t),
                cancel_flag=lambda: self._cancelled,
                expected_sha256=self._release.sha256,
            )
            self.finished_ok.emit(str(path))
        except Exception as exc:  # noqa: BLE001
            self.finished_err.emit(str(exc))


class UpdateDialog(QDialog):
    """Release notes viewer & one-click updater dialog."""

    ignore_version_requested = Signal(str)
    quit_for_update_requested = Signal()

    def __init__(self, release: ReleaseInfo, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("SettingsDialog")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.setWindowTitle(f"发现新版本 {release.tag_name} — PaperPulse")
        self.resize(560, 440)
        self.setMinimumSize(480, 380)

        self._release = release
        self._dl_worker: UpdateDownloadWorker | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        title = QLabel(f"🎉 {release.title}")
        title.setStyleSheet("font-size: 16px; font-weight: 700;")
        layout.addWidget(title)

        size_hint = (
            f" · 安装包约 {release.installer_size / 1048576:.1f} MB"
            if release.installer_size > 0
            else ""
        )
        ver_lbl = QLabel(f"当前版本：v{__version__}  →  最新版本：{release.tag_name}{size_hint}")
        ver_lbl.setObjectName("MutedLabel")
        layout.addWidget(ver_lbl)

        self.notes_browser = QTextBrowser()
        self.notes_browser.setOpenExternalLinks(True)
        self.notes_browser.setMarkdown(release.notes or "暂无详细更新日志，可点击下方按钮前往 GitHub Release 查看。")
        layout.addWidget(self.notes_browser, 1)

        mode_tip = (
            "点击「一键下载并更新」将自动覆盖升级并保留全部订阅、收藏与本地缓存。"
            if getattr(sys, "frozen", False)
            else "当前为源码运行模式：可在目录执行 git pull 更新，或下载下方安装程序体验独立版。"
        )
        tip_lbl = QLabel(mode_tip)
        tip_lbl.setObjectName("MutedLabel")
        tip_lbl.setWordWrap(True)
        layout.addWidget(tip_lbl)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

        self.status_lbl = QLabel("")
        self.status_lbl.setObjectName("MutedLabel")
        self.status_lbl.setVisible(False)
        layout.addWidget(self.status_lbl)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self.ignore_btn = QPushButton("忽略此版本")
        self.ignore_btn.setObjectName("SecondaryBtn")
        self.ignore_btn.clicked.connect(self._on_ignore)
        btn_row.addWidget(self.ignore_btn)

        self.browser_btn = QPushButton("🌐 浏览器打开")
        self.browser_btn.setObjectName("SecondaryBtn")
        self.browser_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(release.html_url)))
        btn_row.addWidget(self.browser_btn)

        btn_row.addStretch(1)

        self.close_btn = QPushButton("稍后提醒")
        self.close_btn.setObjectName("SecondaryBtn")
        self.close_btn.clicked.connect(self._on_cancel_or_close)
        btn_row.addWidget(self.close_btn)

        self.update_btn = QPushButton(
            "⬇️ 一键下载并更新" if getattr(sys, "frozen", False) else "⬇️ 下载安装程序"
        )
        self.update_btn.setObjectName("PrimaryBtn")
        self.update_btn.setEnabled(bool(release.installer_url))
        self.update_btn.clicked.connect(self._start_download)
        btn_row.addWidget(self.update_btn)
        layout.addLayout(btn_row)

    def _on_ignore(self) -> None:
        self.ignore_version_requested.emit(self._release.version)
        self.reject()

    def _on_cancel_or_close(self) -> None:
        if self._dl_worker and self._dl_worker.isRunning():
            self._dl_worker.request_cancel()
            self.status_lbl.setText("正在取消下载...")
            return
        self.reject()

    def _start_download(self) -> None:
        if not self._release.installer_url:
            QDesktopServices.openUrl(QUrl(self._release.html_url))
            return
        self.update_btn.setEnabled(False)
        self.ignore_btn.setEnabled(False)
        self.close_btn.setText("取消下载")
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.status_lbl.setVisible(True)
        self.status_lbl.setText("正在连接 GitHub Releases 下载安装包...")

        self._dl_worker = UpdateDownloadWorker(self._release, parent=self)
        self._dl_worker.progress.connect(self._on_progress)
        self._dl_worker.finished_ok.connect(self._on_download_ok)
        self._dl_worker.finished_err.connect(self._on_download_err)
        self._dl_worker.start()

    def _on_progress(self, downloaded: int, total: int) -> None:
        if total > 0:
            pct = max(0, min(100, int(downloaded * 100 / total)))
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(pct)
            self.status_lbl.setText(
                f"正在下载：{downloaded / 1048576:.1f} / {total / 1048576:.1f} MB ({pct}%)"
            )
        else:
            self.progress_bar.setRange(0, 0)
            self.status_lbl.setText(f"正在下载：{downloaded / 1048576:.1f} MB...")

    def _on_download_ok(self, file_path: str) -> None:
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self.status_lbl.setText("下载完成，正在启动升级安装程序...")
        ok, should_quit, msg = launch_installer_update(Path(file_path))
        if not ok:
            self.update_btn.setEnabled(True)
            self.ignore_btn.setEnabled(True)
            self.close_btn.setText("关闭")
            QMessageBox.warning(self, "启动升级失败", msg)
            return
        if should_quit:
            self.accept()
            self.quit_for_update_requested.emit()
        else:
            self.update_btn.setEnabled(True)
            self.close_btn.setText("关闭")
            QMessageBox.information(self, "已启动安装程序", msg)
            self.accept()

    def _on_download_err(self, err: str) -> None:
        self.progress_bar.setVisible(False)
        self.update_btn.setEnabled(True)
        self.ignore_btn.setEnabled(True)
        self.close_btn.setText("稍后提醒")
        self.status_lbl.setText(f"下载失败：{err[:120]}")
        if "已取消" not in err:
            QMessageBox.warning(
                self,
                "下载更新失败",
                f"自动下载失败：{err}\n\n可点击「🌐 浏览器打开」前往 GitHub Releases 手动下载安装包。",
            )
