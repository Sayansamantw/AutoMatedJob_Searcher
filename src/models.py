"""Core data models and normalization utilities for job postings."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from bs4 import BeautifulSoup

TRACKING_QUERY_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "ref",
    "source",
    "gh_src",
}


def strip_html(raw_html: str) -> str:
    """Convert raw HTML fragments to clean plain text."""
    if not raw_html:
        return ""
    if "<" not in raw_html and ">" not in raw_html:
        return re.sub(r"\s+", " ", raw_html).strip()
    soup = BeautifulSoup(raw_html, "html.parser")
    text = soup.get_text(separator=" ")
    return re.sub(r"\s+", " ", text).strip()


def canonicalize_url(url: str) -> str:
    """Strip common tracking query parameters for reliable deduplication."""
    if not url:
        return ""
    try:
        parsed = urlparse(url.strip())
        filtered_query = [
            (k, v)
            for k, v in parse_qsl(parsed.query, keep_blank_values=True)
            if k.lower() not in TRACKING_QUERY_PARAMS
        ]
        clean = parsed._replace(
            path=parsed.path.rstrip("/") or "/",
            query=urlencode(filtered_query),
            fragment="",
        )
        return urlunparse(clean)
    except Exception:
        return url.strip()


def compute_job_id(source: str, title: str, company: str, url: str) -> str:
    """Create a deterministic unique hash for a job posting.

    Uses company + normalized title when available so cross-board duplicates
    can also be recognized, while incorporating canonical URL when company/title
    are generic.
    """
    norm_title = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
    norm_company = re.sub(r"[^a-z0-9]+", " ", company.lower()).strip()
    if norm_company and norm_title:
        key = f"{norm_company}|{norm_title}"
    else:
        key = f"{source}|{canonicalize_url(url)}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


@dataclass(slots=True)
class JobPosting:
    """Normalized job posting returned by any job source adapter."""

    title: str
    company: str
    url: str
    source: str
    location: str = "Remote"
    description: str = ""
    posted_at: Optional[datetime] = None
    remote: bool = False
    tags: list[str] = field(default_factory=list)
    salary: str = ""
    job_type: str = ""
    visa_friendly: bool = False
    external_id: str = ""

    @property
    def canonical_id(self) -> str:
        """Return deterministic deduplication ID for this job."""
        return compute_job_id(self.source, self.title, self.company, self.url)

    @property
    def age_days(self) -> Optional[int]:
        """Return age in whole days relative to UTC now, or None if unknown."""
        if self.posted_at is None:
            return None
        dt = self.posted_at
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        delta = datetime.now(timezone.utc) - dt.astimezone(timezone.utc)
        return max(0, delta.days)


@dataclass(slots=True)
class ScoredJob:
    """Job posting enriched with relevance score, category, and match reasons."""

    job: JobPosting
    score: int
    category: str
    matched_skills: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    ai_summary: str = ""
