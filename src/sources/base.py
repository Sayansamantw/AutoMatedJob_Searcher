"""Shared HTTP client and date parsing utilities for job source adapters."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)

DEFAULT_HEADERS = {
    "User-Agent": "AutoMatedJobSearcher/1.0 (+https://github.com/job-radar-bot)",
    "Accept": "application/json, application/xml, text/xml;q=0.9, */*;q=0.8",
}


def build_session(timeout_retries: int = 2) -> requests.Session:
    """Create a requests Session with lightweight retry/backoff settings."""
    session = requests.Session()
    retry = Retry(
        total=timeout_retries,
        backoff_factor=0.6,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update(DEFAULT_HEADERS)
    return session


def fetch_json(
    session: requests.Session,
    url: str,
    params: Optional[dict[str, Any]] = None,
    timeout: int = 20,
) -> Any:
    """Perform a GET request and return parsed JSON or raise on HTTP error."""
    resp = session.get(url, params=params, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def fetch_text(
    session: requests.Session,
    url: str,
    params: Optional[dict[str, Any]] = None,
    timeout: int = 20,
) -> str:
    """Perform a GET request and return response text or raise on HTTP error."""
    resp = session.get(url, params=params, timeout=timeout)
    resp.raise_for_status()
    return resp.text


def parse_datetime(value: Any) -> Optional[datetime]:
    """Parse ISO-8601, RFC-2822, or epoch timestamp strings/ints into UTC datetime."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        ts = float(value)
        if ts > 1e12:
            ts /= 1000.0
        return datetime.fromtimestamp(ts, tz=timezone.utc)

    raw = str(value).strip()
    if not raw:
        return None

    if raw.isdigit():
        return parse_datetime(int(raw))

    try:
        iso_candidate = raw.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso_candidate)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        pass

    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        logger.debug("Unparseable date string: %s", raw)
        return None
