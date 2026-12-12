"""Optional Adzuna API adapter (adds deep India, US, and UK coverage if keys are configured)."""

from __future__ import annotations

import logging

import requests

from src.models import JobPosting, strip_html
from src.sources.base import fetch_json, parse_datetime

logger = logging.getLogger(__name__)

ADZUNA_URL = "https://api.adzuna.com/v1/api/jobs/{country}/search/1"
SEARCH_QUERIES = (
    ("in", "software engineer intern OR junior OR fresher"),
    ("in", "ai engineer OR llm OR backend developer"),
    ("us", "software engineer new grad OR ai engineer"),
    ("gb", "software engineer graduate OR ai engineer"),
)


def fetch_adzuna_jobs(
    session: requests.Session,
    app_id: str,
    app_key: str,
) -> list[JobPosting]:
    """Fetch jobs from Adzuna if ADZUNA_APP_ID and ADZUNA_APP_KEY are provided."""
    if not app_id or not app_key:
        logger.info("Adzuna skipped (optional ADZUNA_APP_ID / ADZUNA_APP_KEY not configured).")
        return []

    postings: list[JobPosting] = []
    seen_ids: set[str] = set()
    for country, query in SEARCH_QUERIES:
        data = fetch_json(
            session,
            ADZUNA_URL.format(country=country),
            params={
                "app_id": app_id,
                "app_key": app_key,
                "results_per_page": 25,
                "what": query,
                "max_days_old": 7,
                "content-type": "application/json",
            },
        )
        for item in data.get("results", []):
            ext_id = str(item.get("id", ""))
            if ext_id and ext_id in seen_ids:
                continue
            seen_ids.add(ext_id)
            salary = ""
            if item.get("salary_min") or item.get("salary_max"):
                salary = f"{item.get('salary_min', '')}-{item.get('salary_max', '')}".strip("-")
            loc = ((item.get("location") or {}).get("display_name") or country.upper()).strip()
            postings.append(
                JobPosting(
                    title=strip_html(item.get("title", "")),
                    company=((item.get("company") or {}).get("display_name") or "Unknown").strip(),
                    url=item.get("redirect_url", "").strip(),
                    source=f"Adzuna-{country.upper()}",
                    location=loc,
                    description=strip_html(item.get("description", ""))[:2000],
                    posted_at=parse_datetime(item.get("created")),
                    remote="remote" in loc.lower(),
                    tags=[((item.get("category") or {}).get("label") or "")],
                    salary=salary,
                    external_id=ext_id,
                )
            )
    return postings
