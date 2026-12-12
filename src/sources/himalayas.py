"""Himalayas public remote jobs API adapter."""

from __future__ import annotations

import requests

from src.models import JobPosting, strip_html
from src.sources.base import fetch_json, parse_datetime

HIMALAYAS_URL = "https://himalayas.app/jobs/api"


def fetch_himalayas_jobs(session: requests.Session) -> list[JobPosting]:
    """Fetch recent remote jobs from Himalayas API."""
    data = fetch_json(session, HIMALAYAS_URL, params={"limit": 100, "offset": 0})
    postings: list[JobPosting] = []
    for item in data.get("jobs", []):
        loc_list = item.get("locationRestrictions") or []
        location = ", ".join(loc_list) if loc_list else "Worldwide Remote"
        salary = ""
        if item.get("minSalary") or item.get("maxSalary"):
            curr = item.get("currency", "USD")
            salary = f"{curr} {item.get('minSalary', '')}-{item.get('maxSalary', '')}".strip("-")
        postings.append(
            JobPosting(
                title=item.get("title", "").strip(),
                company=item.get("companyName", "").strip(),
                url=item.get("applicationLink") or item.get("guid") or "",
                source="Himalayas",
                location=location,
                description=strip_html(item.get("description") or item.get("excerpt") or "")[:2000],
                posted_at=parse_datetime(item.get("pubDate")),
                remote=True,
                tags=[str(c) for c in (item.get("categories") or []) if c],
                salary=salary,
                job_type=str(item.get("employmentType") or ""),
                external_id=str(item.get("guid") or ""),
            )
        )
    return postings
