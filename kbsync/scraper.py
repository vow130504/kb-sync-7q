"""Fetch Help Center articles via the public Zendesk API."""
from __future__ import annotations

import logging
from collections.abc import Iterator

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

log = logging.getLogger(__name__)

BASE_URL = "https://support.optisigns.com"


def make_session() -> requests.Session:
    """HTTP session with retry + exponential backoff (429 / 5xx)."""
    retry = Retry(
        total=5,
        backoff_factor=1.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
        respect_retry_after_header=True,
    )
    s = requests.Session()
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.headers["User-Agent"] = "kb-sync/1.0 (take-home test)"
    return s


def fetch_articles(
    locale: str = "en-us",
    limit: int | None = None,
    session: requests.Session | None = None,
) -> Iterator[dict]:
    """Yield published articles, newest first, following Zendesk pagination."""
    session = session or make_session()
    url: str | None = (
        f"{BASE_URL}/api/v2/help_center/{locale}/articles.json"
        "?per_page=100&sort_by=updated_at&sort_order=desc"
    )
    count = 0
    while url:
        resp = session.get(url, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        for article in data.get("articles", []):
            if article.get("draft") or not article.get("body"):
                continue
            yield article
            count += 1
            if limit and count >= limit:
                return
        url = data.get("next_page")
    log.info("fetched %d articles", count)
