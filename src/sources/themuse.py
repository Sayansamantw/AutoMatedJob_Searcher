"""The Muse public jobs API adapter (strong coverage for Entry Level & Internships)."""

from __future__ import annotations

import requests

from src.models import JobPosting, strip_html
from src.sources.base import fetch_json, parse_datetime

THEMUSE_URL = "https://www.themuse.com/api/public/jobs"
LEVELS = ("Entry Level", "Internship", "Mid Level")
CATEGORIES = ("Software Engineering", "Data Science")


def fetch_themuse_jobs(session: requests.Session) -> list[JobPosting]:
    """Fetch Software Engineering and Data Science jobs from The Muse."""
    postings: list[JobPosting] = []
    seen_ids: set[str] = set()

    for level in LEVELS:
        for category in CATEGORIES:
            data = fetch_json(
                session,
                THEMUSE_URL,
                params={"category": category, "level": level, "page": 0},
            )
            for item in data.get("results", []):
                ext_id = str(item.get("id", ""))
                if ext_id and ext_id in seen_ids:
                    continue
                seen_ids.add(ext_id)

                locs = [loc.get("name", "") for loc in item.get("locations", []) if loc.get("name")]
                location = ", ".join(locs) if locs else "Flexible / Remote"
                is_remote = any("remote" in loc.lower() or "flexible" in loc.lower() for loc in locs)
                company_name = (item.get("company") or {}).get("name", "").strip()
                landing_page = (item.get("refs") or {}).get("landing_page", "")
                levels_tags = [lv.get("name", "") for lv in item.get("levels", []) if lv.get("name")]

                postings.append(
                    JobPosting(
                        title=item.get("name", "").strip(),
                        company=company_name,
                        url=landing_page.strip(),
                        source="TheMuse",
                        location=location,
                        description=strip_html(item.get("contents", ""))[:2000],
                        posted_at=parse_datetime(item.get("publication_date")),
                        remote=is_remote,
                        tags=[category, *levels_tags],
                        job_type=level,
                        external_id=ext_id,
                    )
                )
    return postings
