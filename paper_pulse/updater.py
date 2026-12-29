from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import httpx

from . import GITHUB_REPO, __version__
from .storage import get_app_dir

_VER_PART_RE = re.compile(r"\d+")


@dataclass(frozen=True)
class ReleaseInfo:
    version: str
    tag_name: str
    title: str
    notes: str
    html_url: str
    installer_url: str = ""
    installer_name: str = ""
    installer_size: int = 0
    sha256: str = ""


def parse_version(raw: str) -> tuple[int, ...]:
    nums = [int(x) for x in _VER_PART_RE.findall(raw or "")]
    return tuple(nums) if nums else (0,)


def is_newer_version(latest: str, current: str) -> bool:
    lv = parse_version(latest)
    cv = parse_version(current)
    max_len = max(len(lv), len(cv))
    lv_pad = lv + (0,) * (max_len - len(lv))
    cv_pad = cv + (0,) * (max_len - len(cv))
    return lv_pad > cv_pad


def parse_release_payload(
    data: dict[str, Any],
    *,
    current_version: str = __version__,
) -> ReleaseInfo | None:
    if not isinstance(data, dict):
        return None
    if data.get("draft") or data.get("prerelease"):
        return None

    tag = str(data.get("tag_name") or "").strip()
    if not tag or not is_newer_version(tag, current_version):
        return None

    version = tag.lstrip("vV").strip()
    assets = data.get("assets") or []
    chosen: dict[str, Any] | None = None
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "")
        if name.lower().endswith(".exe"):
            if "setup" in name.lower():
                chosen = asset
                break
            if chosen is None:
                chosen = asset

    sha256 = ""
    if chosen:
        digest = str(chosen.get("digest") or "").strip()
        if digest.lower().startswith("sha256:"):
            sha256 = digest.split(":", 1)[1].strip().lower()

    return ReleaseInfo(
        version=version,
        tag_name=tag,
        title=str(data.get("name") or f"PaperPulse {tag}").strip(),
        notes=str(data.get("body") or "").strip(),
        html_url=str(data.get("html_url") or f"https://github.com/{GITHUB_REPO}/releases/tag/{tag}"),
        installer_url=str(chosen.get("browser_download_url") or "") if chosen else "",
        installer_name=str(chosen.get("name") or "") if chosen else "",
        installer_size=int(chosen.get("size") or 0) if chosen else 0,
        sha256=sha256,
    )


def check_latest_release(
    *,
    current_version: str = __version__,
    repo: str = GITHUB_REPO,
    timeout: float = 10.0,
) -> ReleaseInfo | None:
    """Query GitHub Releases API for a newer stable release. Returns ReleaseInfo or None."""
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"PaperPulse/{current_version}",
    }
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        resp = client.get(url, headers=headers)
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        payload = resp.json()
    return parse_release_payload(payload, current_version=current_version)


def download_installer(
    url: str,
    filename: str,
    *,
    progress_cb: Callable[[int, int], None] | None = None,
    cancel_flag: Callable[[], bool] | None = None,
    expected_sha256: str = "",
    timeout: float = 90.0,
) -> Path:
    """Download the installer executable to temp directory with resume retry and SHA-256 check."""
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", filename or "PaperPulse-Setup.exe")
    dl_dir = Path(tempfile.gettempdir()) / "PaperPulseUpdates"
    dl_dir.mkdir(parents=True, exist_ok=True)
    target = dl_dir / safe_name
    part = dl_dir / f"{safe_name}.part"
    part.unlink(missing_ok=True)

    http_timeout = httpx.Timeout(connect=25.0, read=timeout, write=30.0, pool=15.0)
    downloaded = 0
    total = 0

    with httpx.Client(timeout=http_timeout, follow_redirects=True) as client:
        for attempt in range(3):
            headers = {"User-Agent": f"PaperPulse/{__version__}"}
            mode = "wb"
            if downloaded > 0:
                headers["Range"] = f"bytes={downloaded}-"
                mode = "ab"
            try:
                with client.stream("GET", url, headers=headers) as resp:
                    if downloaded > 0 and resp.status_code == 200:
                        # Server ignored Range; restart cleanly from 0
                        downloaded = 0
                        mode = "wb"
                    resp.raise_for_status()
                    clen = int(resp.headers.get("Content-Length") or 0)
                    if resp.status_code == 206 and clen > 0:
                        total = downloaded + clen
                    elif clen > 0:
                        total = clen
                    with part.open(mode) as fh:
                        for chunk in resp.iter_bytes(chunk_size=65536):
                            if cancel_flag and cancel_flag():
                                raise RuntimeError("已取消下载")
                            if not chunk:
                                continue
                            fh.write(chunk)
                            downloaded += len(chunk)
                            if progress_cb:
                                progress_cb(downloaded, total)
                break
            except (httpx.TimeoutException, httpx.TransportError):
                if attempt == 2:
                    raise
                continue

    if expected_sha256:
        hasher = hashlib.sha256()
        with part.open("rb") as fh:
            for block in iter(lambda: fh.read(262144), b""):
                hasher.update(block)
        actual = hasher.hexdigest().lower()
        if actual != expected_sha256.lower():
            part.unlink(missing_ok=True)
            raise RuntimeError("安装包 SHA-256 校验失败，请通过浏览器重新下载。")

    os.replace(part, target)
    return target


def launch_installer_update(installer_path: Path) -> tuple[bool, bool, str]:
    """Launch downloaded installer. Returns (ok, should_quit_app, message)."""
    if not installer_path.exists():
        return False, False, f"未找到已下载的安装包：{installer_path}"

    creationflags = 0
    if sys.platform == "win32":
        creationflags = (
            getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        )

    try:
        if getattr(sys, "frozen", False):
            install_dir = str(get_app_dir())
            subprocess.Popen(
                [
                    str(installer_path),
                    "/SILENT",
                    "/CLOSEAPPLICATIONS",
                    f"/DIR={install_dir}",
                    "/relaunch=1",
                ],
                creationflags=creationflags,
                close_fds=True,
            )
            return True, True, "正在启动自动升级程序，升级完成后将自动重新打开 PaperPulse（保留全部订阅与收藏）。"

        subprocess.Popen(
            [str(installer_path)],
            creationflags=creationflags,
            close_fds=True,
        )
        return True, False, "已打开安装向导；若你当前通过源码运行，也可在项目目录执行 git pull 更新源码。"
    except OSError as exc:
        return False, False, f"启动安装程序失败：{exc}"
