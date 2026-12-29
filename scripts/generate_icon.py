"""Generate a multi-resolution Windows .ico file from PaperPulse's vector app icon."""

from __future__ import annotations

import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QGuiApplication

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from paper_pulse.ui.theme import build_app_icon  # noqa: E402


def build_ico_bytes(sizes: tuple[int, ...] = (16, 24, 32, 48, 64, 128, 256)) -> bytes:
    png_blobs: list[tuple[int, bytes]] = []
    for sz in sizes:
        icon = build_app_icon(sz)
        pm = icon.pixmap(sz, sz)
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        pm.save(buf, "PNG")
        png_blobs.append((sz, bytes(buf.data())))
        buf.close()

    count = len(png_blobs)
    header = struct.pack("<HHH", 0, 1, count)
    offset = 6 + 16 * count
    entries: list[bytes] = []
    payload: list[bytes] = []
    for sz, blob in png_blobs:
        dim = 0 if sz >= 256 else sz
        entries.append(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(blob), offset))
        payload.append(blob)
        offset += len(blob)
    return header + b"".join(entries) + b"".join(payload)


def main() -> int:
    app = QGuiApplication.instance() or QGuiApplication(sys.argv)
    _ = app
    out_path = PROJECT_ROOT / "paper_pulse" / "data" / "paper_pulse.ico"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(build_ico_bytes())
    print(f"Generated {out_path} ({out_path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
