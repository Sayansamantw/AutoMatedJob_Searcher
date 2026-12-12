"""Arbeitnow public job board API adapter (Europe, US, Visa-sponsored, Remote)."""

from __future__ import annotations

import requests

from src.models import JobPosting, strip_html
from src.sources.base import fetch_json, parse_datetime

ARBEITNOW_URL = "https://www.arbeitnow.com/api/job-board-api"


def fetch_arbeitnow_jobs(session: requests.Session, pages: int = 2) -> list[JobPosting]:
    """Fetch recent postings from Arbeitnow across multiple pages."""
    postings: list[JobPosting] = []
    for page in range(1, pages + 1):
        data = fetch_json(session, ARBEITNOW_URL, params={"page": page})
        items = data.get("data", [])
        if not items:
            break
        for item in items:
            tags = [str(t) for t in item.get("tags", []) if t]
            visa_flag = bool(item.get("visa_sponsorship")) or any(
                "visa" in t.lower() for t in tags
            )
            postings.append(
                JobPosting(
                    title=item.get("title", "").strip(),
                    company=item.get("company_name", "").strip(),
                    url=item.get("url", "").strip(),
                    source="Arbeitnow",
                    location=item.get("location") or ("Remote" if item.get("remote") else "Europe"),
                    description=strip_html(item.get("description", ""))[:2000],
                    posted_at=parse_datetime(item.get("created_at")),
                    remote=bool(item.get("remote", False)),
                    tags=tags,
                    job_type=", ".join(item.get("job_types", []) or []),
                    visa_friendly=visa_flag,
                    external_id=str(item.get("slug", "")),
                )
            )
    return postings
