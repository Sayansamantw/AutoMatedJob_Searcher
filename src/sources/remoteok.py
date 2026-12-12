"""RemoteOK public JSON API adapter."""

from __future__ import annotations

import requests

from src.models import JobPosting, strip_html
from src.sources.base import fetch_json, parse_datetime

REMOTEOK_URL = "https://remoteok.com/api"


def fetch_remoteok_jobs(session: requests.Session) -> list[JobPosting]:
    """Fetch remote engineering/AI jobs from RemoteOK public JSON feed."""
    data = fetch_json(session, REMOTEOK_URL)
    if not isinstance(data, list):
        return []

    postings: list[JobPosting] = []
    for item in data:
        if not isinstance(item, dict) or not item.get("position"):
            continue
        salary = ""
        if item.get("salary_min") or item.get("salary_max"):
            salary = f"USD {item.get('salary_min', '')}-{item.get('salary_max', '')}".strip("-")
        postings.append(
            JobPosting(
                title=str(item.get("position", "")).strip(),
                company=str(item.get("company", "")).strip(),
                url=str(item.get("apply_url") or item.get("url") or "").strip(),
                source="RemoteOK",
                location=str(item.get("location") or "Remote").strip(),
                description=strip_html(str(item.get("description") or ""))[:2000],
                posted_at=parse_datetime(item.get("date") or item.get("epoch")),
                remote=True,
                tags=[str(t) for t in (item.get("tags") or []) if t],
                salary=salary,
                external_id=str(item.get("id", "")),
            )
        )
    return postings[:100]
