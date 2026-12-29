from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date, timedelta
import os
import urllib.request

import httpx

from ..models import Paper

USER_AGENT = "PaperPulse/1.1 (Desktop Literature Tracker; mailto:paperpulse@example.org)"


def _has_system_proxy() -> bool:
    if any(
        os.environ.get(k)
        for k in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy")
    ):
        return True
    try:
        return bool(urllib.request.getproxies())
    except Exception:  # noqa: BLE001
        return False


class FallbackHttpClient:
    """Thin httpx.Client wrapper that auto-falls back to direct connection when system proxy fails."""

    def __init__(self, *, timeout: float = 20.0, headers: dict[str, str] | None = None) -> None:
        self._timeout = float(timeout)
        self._headers = dict(headers or {"User-Agent": USER_AGENT})
        self._proxy_present = _has_system_proxy()
        self._use_direct = False
        self._proxy_client: httpx.Client | None = None
        self._direct_client: httpx.Client | None = None

    def _get_client(self, *, trust_env: bool) -> httpx.Client:
        if trust_env:
            if self._proxy_client is None:
                connect_t = min(7.0, self._timeout) if self._proxy_present else self._timeout
                self._proxy_client = httpx.Client(
                    timeout=httpx.Timeout(
                        connect=connect_t,
                        read=self._timeout,
                        write=self._timeout,
                        pool=connect_t,
                    ),
                    follow_redirects=True,
                    headers=self._headers,
                    trust_env=True,
                )
            return self._proxy_client

        if self._direct_client is None:
            self._direct_client = httpx.Client(
                timeout=httpx.Timeout(
                    connect=min(12.0, self._timeout),
                    read=self._timeout,
                    write=self._timeout,
                    pool=10.0,
                ),
                follow_redirects=True,
                headers=self._headers,
                trust_env=False,
            )
        return self._direct_client

    def get(self, url: str, **kwargs) -> httpx.Response:
        if self._use_direct or not self._proxy_present:
            return self._get_client(trust_env=not self._use_direct).get(url, **kwargs)
        try:
            return self._get_client(trust_env=True).get(url, **kwargs)
        except (httpx.TimeoutException, httpx.TransportError, OSError):
            self._use_direct = True
            return self._get_client(trust_env=False).get(url, **kwargs)

    def close(self) -> None:
        if self._proxy_client is not None:
            self._proxy_client.close()
            self._proxy_client = None
        if self._direct_client is not None:
            self._direct_client.close()
            self._direct_client = None

    def __enter__(self) -> FallbackHttpClient:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()


def build_http_client(timeout: float = 20.0) -> FallbackHttpClient:
    return FallbackHttpClient(timeout=timeout, headers={"User-Agent": USER_AGENT})


def lookback_start_date(lookback_days: int) -> str:
    days = max(1, int(lookback_days))
    return (date.today() - timedelta(days=days)).isoformat()


def today_iso() -> str:
    return date.today().isoformat()


class BaseFetcher(ABC):
    source_name: str = ""

    @abstractmethod
    def fetch(
        self,
        query: str,
        *,
        max_results: int = 12,
        lookback_days: int = 180,
        topic_id: str | None = None,
    ) -> list[Paper]:
        """Fetch latest papers matching query."""
