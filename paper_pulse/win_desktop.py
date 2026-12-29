from __future__ import annotations

import ctypes
import sys
from pathlib import Path

RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAME = "PaperPulse"

WM_WINDOWPOSCHANGING = 0x0046
HWND_BOTTOM = 1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010


def is_windows() -> bool:
    return sys.platform == "win32"


if is_windows():
    from ctypes import wintypes

    class _WINDOWPOS(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("hwndInsertAfter", wintypes.HWND),
            ("x", ctypes.c_int),
            ("y", ctypes.c_int),
            ("cx", ctypes.c_int),
            ("cy", ctypes.c_int),
            ("flags", ctypes.c_uint),
        ]

    _user32 = ctypes.windll.user32
    _user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint,
    ]
    _user32.SetWindowPos.restype = wintypes.BOOL


def send_window_to_bottom(hwnd: int) -> None:
    """Keep a widget pinned politely behind regular desktop windows."""
    if not is_windows() or not hwnd:
        return
    try:
        _user32.SetWindowPos(
            wintypes.HWND(hwnd),
            wintypes.HWND(HWND_BOTTOM),
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
        )
    except Exception:  # noqa: BLE001
        pass


def patch_windowposchanging_to_bottom(message_ptr: object) -> bool:
    """Intercept WM_WINDOWPOSCHANGING in Qt nativeEvent to pin HWND to desktop bottom."""
    if not is_windows():
        return False
    try:
        addr = int(message_ptr)  # type: ignore[arg-type]
        msg = wintypes.MSG.from_address(addr)
        if msg.message == WM_WINDOWPOSCHANGING and msg.lParam:
            wp = _WINDOWPOS.from_address(msg.lParam)
            wp.hwndInsertAfter = HWND_BOTTOM
            wp.flags &= ~SWP_NOZORDER
            return False  # Let Qt continue processing move/resize with bottom Z-order
    except Exception:  # noqa: BLE001
        pass
    return False


def get_autostart_command() -> str:
    """Build the Windows Run registry command line using pythonw.exe (no console window)."""
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).resolve()}"'

    exe_path = Path(sys.executable).resolve()
    pythonw = exe_path.with_name("pythonw.exe")
    runner = pythonw if pythonw.exists() else exe_path
    project_root = Path(__file__).resolve().parent.parent
    entry_script = project_root / "run_widget.py"
    return f'"{runner}" "{entry_script}"'


def is_autostart_enabled() -> bool:
    if not is_windows():
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, RUN_VALUE_NAME)
            return bool(val)
    except FileNotFoundError:
        return False
    except OSError:
        return False


def set_autostart(enabled: bool) -> tuple[bool, str]:
    if not is_windows():
        return False, "仅支持 Windows 系统开机自启设置。"
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_SET_VALUE
        ) as key:
            if enabled:
                cmd = get_autostart_command()
                winreg.SetValueEx(key, RUN_VALUE_NAME, 0, winreg.REG_SZ, cmd)
                return True, f"已开启开机自启：{cmd}"
            try:
                winreg.DeleteValue(key, RUN_VALUE_NAME)
            except FileNotFoundError:
                pass
            return True, "已关闭开机自启。"
    except OSError as exc:
        return False, f"写入 Windows 注册表失败：{exc}"
