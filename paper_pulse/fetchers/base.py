from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date, timedelta

import httpx

from ..models import Paper

USER_AGENT = "PaperPulse/1.0 (Desktop Literature Tracker; mailto:paperpulse@example.org)"


def build_http_client(timeout: float = 20.0) -> httpx.Client:
    return httpx.Client(
        timeout=timeout,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    )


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
