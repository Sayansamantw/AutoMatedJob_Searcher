"""Jobicy public remote tech jobs API adapter."""

from __future__ import annotations

import requests

from src.models import JobPosting, strip_html
from src.sources.base import fetch_json, parse_datetime

JOBICY_URL = "https://jobicy.com/api/v2/remote-jobs"


def fetch_jobicy_jobs(session: requests.Session) -> list[JobPosting]:
    """Fetch remote engineering and AI jobs from Jobicy."""
    postings: list[JobPosting] = []
    for industry in ("dev", "data-science"):
        data = fetch_json(session, JOBICY_URL, params={"count": 50, "industry": industry})
        for item in data.get("jobs", []):
            salary = ""
            if item.get("annualSalaryMin") or item.get("annualSalaryMax"):
                curr = item.get("salaryCurrency", "USD")
                salary = f"{curr} {item.get('annualSalaryMin', '')}-{item.get('annualSalaryMax', '')}".strip("-")
            postings.append(
                JobPosting(
                    title=strip_html(item.get("jobTitle", "")),
                    company=strip_html(item.get("companyName", "")),
                    url=item.get("url", "").strip(),
                    source="Jobicy",
                    location=item.get("jobGeo") or "Remote",
                    description=strip_html(
                        item.get("jobDescription") or item.get("jobExcerpt") or ""
                    )[:2000],
                    posted_at=parse_datetime(item.get("pubDate")),
                    remote=True,
                    tags=[str(item.get("jobLevel", "")), str(industry)],
                    salary=salary,
                    job_type=", ".join(item.get("jobType", []) or [])
                    if isinstance(item.get("jobType"), list)
                    else str(item.get("jobType", "")),
                    external_id=str(item.get("id", "")),
                )
            )
    return postings
