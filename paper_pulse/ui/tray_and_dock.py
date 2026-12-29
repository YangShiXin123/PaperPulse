from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QEasingCurve, QObject, QPoint, QPropertyAnimation, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QGuiApplication, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon, QWidget

from ..models import DESKTOP_MODE_DESKTOP, DESKTOP_MODE_NORMAL, DESKTOP_MODE_TOP


class EdgeDockController(QObject):
    """Handles screen-edge magnetic snapping and smooth hover auto-hide."""

    SNAP_MARGIN = 22
    PEEK_STRIP = 12

    def __init__(
        self,
        widget: QWidget,
        *,
        can_auto_hide: Callable[[], bool],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._widget = widget
        self._can_auto_hide = can_auto_hide
        self._docked_edge: str = ""
        self._is_hidden_at_edge: bool = False
        self._expanded_pos: QPoint | None = None

        self._anim = QPropertyAnimation(widget, b"pos", self)
        self._anim.setDuration(200)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.setInterval(450)
        self._hide_timer.timeout.connect(self.collapse_if_allowed)

    @property
    def docked_edge(self) -> str:
        return self._docked_edge

    @property
    def is_collapsed(self) -> bool:
        return self._is_hidden_at_edge

    def _screen_avail(self):
        screen = self._widget.screen() or QGuiApplication.primaryScreen()
        return screen.availableGeometry()

    def snap_to_screen_edge(self, *, snap_enabled: bool) -> str:
        avail = self._screen_avail()
        geo = self._widget.frameGeometry()
        x, y = geo.x(), geo.y()
        edge = ""

        if snap_enabled:
            if abs(x - avail.left()) <= self.SNAP_MARGIN or x < avail.left():
                x = avail.left()
                edge = "left"
            elif abs(geo.right() - avail.right()) <= self.SNAP_MARGIN or geo.right() > avail.right():
                x = avail.right() - geo.width() + 1
                edge = "right"

            if abs(y - avail.top()) <= self.SNAP_MARGIN or y < avail.top():
                y = avail.top()
                if not edge:
                    edge = "top"
            elif geo.bottom() > avail.bottom():
                y = max(avail.top(), avail.bottom() - geo.height() + 1)

            if x != geo.x() or y != geo.y():
                self._widget.move(x, y)
        else:
            # Still detect if user parked right against an edge
            if x <= avail.left() + 4:
                edge = "left"
            elif geo.right() >= avail.right() - 4:
                edge = "right"
            elif y <= avail.top() + 4:
                edge = "top"

        self._docked_edge = edge
        self._is_hidden_at_edge = False
        self._expanded_pos = self._widget.pos()
        return edge

    def on_mouse_enter(self) -> None:
        self._hide_timer.stop()
        if self._is_hidden_at_edge:
            self.expand()

    def on_mouse_leave(self) -> None:
        if self._docked_edge and self._can_auto_hide():
            self._hide_timer.start()

    def cancel_pending_hide(self) -> None:
        self._hide_timer.stop()

    def collapse_if_allowed(self) -> None:
        if not self._docked_edge or self._is_hidden_at_edge:
            return
        if not self._can_auto_hide():
            return
        avail = self._screen_avail()
        geo = self._widget.frameGeometry()
        self._expanded_pos = self._widget.pos()

        if self._docked_edge == "left":
            target = QPoint(avail.left() - geo.width() + self.PEEK_STRIP, geo.y())
        elif self._docked_edge == "right":
            target = QPoint(avail.right() - self.PEEK_STRIP + 1, geo.y())
        elif self._docked_edge == "top":
            target = QPoint(geo.x(), avail.top() - geo.height() + self.PEEK_STRIP)
        else:
            return

        self._is_hidden_at_edge = True
        self._animate_to(target)

    def expand(self) -> None:
        self._hide_timer.stop()
        if not self._is_hidden_at_edge:
            return
        avail = self._screen_avail()
        geo = self._widget.frameGeometry()
        if self._docked_edge == "left":
            target = QPoint(avail.left(), geo.y())
        elif self._docked_edge == "right":
            target = QPoint(avail.right() - geo.width() + 1, geo.y())
        elif self._docked_edge == "top":
            target = QPoint(geo.x(), avail.top())
        elif self._expanded_pos is not None:
            target = self._expanded_pos
        else:
            return

        self._is_hidden_at_edge = False
        self._animate_to(target)

    def _animate_to(self, target: QPoint) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._widget.pos())
        self._anim.setEndValue(target)
        self._anim.start()


class TrayController(QObject):
    """Windows system tray icon, menu, and new-paper balloon notifications."""

    toggle_visibility_requested = Signal()
    refresh_requested = Signal()
    mode_selected = Signal(str)
    auto_hide_toggled = Signal(bool)
    autostart_toggled = Signal(bool)
    settings_requested = Signal()
    export_bibtex_requested = Signal()
    reset_geometry_requested = Signal()
    check_update_requested = Signal()
    quit_requested = Signal()

    def __init__(self, icon: QIcon, parent=None) -> None:
        super().__init__(parent)
        self.tray = QSystemTrayIcon(icon, parent)
        self.tray.setToolTip("PaperPulse · 最新文献桌面组件")
        self.tray.activated.connect(self._on_activated)

        self.menu = QMenu()
        self.toggle_action = self.menu.addAction("显示 / 隐藏主面板")
        self.toggle_action.triggered.connect(self.toggle_visibility_requested.emit)

        self.refresh_action = self.menu.addAction("↻ 立即刷新文献")
        self.refresh_action.triggered.connect(self.refresh_requested.emit)

        self.menu.addSeparator()

        mode_group = QActionGroup(self.menu)
        mode_group.setExclusive(True)
        self._mode_actions: dict[str, QAction] = {}
        for mode_id, label in (
            (DESKTOP_MODE_DESKTOP, "贴壁底层模式"),
            (DESKTOP_MODE_NORMAL, "常规悬浮窗口"),
            (DESKTOP_MODE_TOP, "始终置顶悬浮"),
        ):
            act = self.menu.addAction(label)
            act.setCheckable(True)
            act.triggered.connect(lambda _checked=False, m=mode_id: self.mode_selected.emit(m))
            mode_group.addAction(act)
            self._mode_actions[mode_id] = act

        self.menu.addSeparator()

        self.auto_hide_action = self.menu.addAction("停靠边缘自动隐藏")
        self.auto_hide_action.setCheckable(True)
        self.auto_hide_action.triggered.connect(self.auto_hide_toggled.emit)

        self.autostart_action = self.menu.addAction("Windows 开机自启")
        self.autostart_action.setCheckable(True)
        self.autostart_action.triggered.connect(self.autostart_toggled.emit)

        self.menu.addSeparator()

        self.settings_action = self.menu.addAction("⚙ 设置与订阅管理...")
        self.settings_action.triggered.connect(self.settings_requested.emit)

        self.export_action = self.menu.addAction("📤 导出收藏 BibTeX...")
        self.export_action.triggered.connect(self.export_bibtex_requested.emit)

        self.reset_geo_action = self.menu.addAction("🔄 重置窗口大小与位置")
        self.reset_geo_action.triggered.connect(self.reset_geometry_requested.emit)

        self.check_update_action = self.menu.addAction("⬆️ 检查软件更新...")
        self.check_update_action.triggered.connect(self.check_update_requested.emit)

        self.menu.addSeparator()

        self.quit_action = self.menu.addAction("退出 PaperPulse")
        self.quit_action.triggered.connect(self.quit_requested.emit)

        self.tray.setContextMenu(self.menu)
        self.tray.show()

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.toggle_visibility_requested.emit()

    def sync_state(
        self,
        *,
        desktop_mode: str,
        auto_hide: bool,
        autostart: bool,
        unread_count: int,
    ) -> None:
        act = self._mode_actions.get(desktop_mode)
        if act is not None:
            act.setChecked(True)
        self.auto_hide_action.setChecked(auto_hide)
        self.autostart_action.setChecked(autostart)
        suffix = f"（{unread_count} 篇未读）" if unread_count > 0 else "（全部已读）"
        self.tray.setToolTip(f"PaperPulse · 最新文献桌面组件 {suffix}")

    def notify(self, title: str, message: str, duration_ms: int = 5000) -> None:
        if self.tray.supportsMessages():
            self.tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, duration_ms)

    def hide(self) -> None:
        self.tray.hide()
