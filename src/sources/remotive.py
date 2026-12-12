"""Remotive public remote jobs API adapter."""

from __future__ import annotations

import requests

from src.models import JobPosting, strip_html
from src.sources.base import fetch_json, parse_datetime

REMOTIVE_URL = "https://remotive.com/api/remote-jobs"
CATEGORIES = ("software-dev", "data", "devops-sysadmin")


def fetch_remotive_jobs(session: requests.Session) -> list[JobPosting]:
    """Fetch software & AI/data remote jobs from Remotive."""
    postings: list[JobPosting] = []
    seen_ids: set[str] = set()

    for category in CATEGORIES:
        data = fetch_json(session, REMOTIVE_URL, params={"category": category, "limit": 60})
        for item in data.get("jobs", []):
            ext_id = str(item.get("id", ""))
            if ext_id and ext_id in seen_ids:
                continue
            seen_ids.add(ext_id)
            postings.append(
                JobPosting(
                    title=item.get("title", "").strip(),
                    company=item.get("company_name", "").strip(),
                    url=item.get("url", "").strip(),
                    source="Remotive",
                    location=item.get("candidate_required_location") or "Remote",
                    description=strip_html(item.get("description", ""))[:2000],
                    posted_at=parse_datetime(item.get("publication_date")),
                    remote=True,
                    tags=[str(t) for t in item.get("tags", []) if t],
                    salary=item.get("salary", "") or "",
                    job_type=item.get("job_type", "") or "",
                    external_id=ext_id,
                )
            )
    return postings
