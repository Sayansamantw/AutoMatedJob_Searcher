"""Public Greenhouse and Lever ATS company job board adapters."""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

from src.models import JobPosting, strip_html
from src.sources.base import fetch_json, parse_datetime

logger = logging.getLogger(__name__)

GREENHOUSE_API = "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"
LEVER_API = "https://api.lever.co/v0/postings/{slug}?mode=json"
ASHBY_API = "https://api.ashbyhq.com/posting-api/job-board/{slug}"


def _fetch_single_greenhouse(session: requests.Session, slug: str) -> list[JobPosting]:
    data = fetch_json(session, GREENHOUSE_API.format(slug=slug), timeout=15)
    jobs: list[JobPosting] = []
    for item in data.get("jobs", []):
        loc = ((item.get("location") or {}).get("name") or "").strip()
        is_remote = "remote" in loc.lower()
        depts = [d.get("name", "") for d in (item.get("departments") or []) if d.get("name")]
        jobs.append(
            JobPosting(
                title=item.get("title", "").strip(),
                company=slug.replace("-", " ").title(),
                url=item.get("absolute_url", "").strip(),
                source="Greenhouse",
                location=loc or "Unspecified",
                description=strip_html(item.get("content", ""))[:2000],
                posted_at=parse_datetime(item.get("updated_at") or item.get("first_published")),
                remote=is_remote,
                tags=depts,
                external_id=f"gh:{slug}:{item.get('id', '')}",
            )
        )
    return jobs


def _fetch_single_lever(session: requests.Session, slug: str) -> list[JobPosting]:
    data = fetch_json(session, LEVER_API.format(slug=slug), timeout=15)
    if not isinstance(data, list):
        return []
    jobs: list[JobPosting] = []
    for item in data:
        cats = item.get("categories") or {}
        loc = (cats.get("location") or item.get("workplaceType") or "").strip()
        workplace = (item.get("workplaceType") or "").lower()
        is_remote = workplace == "remote" or "remote" in loc.lower()
        tags = [str(v) for v in (cats.get("team"), cats.get("department"), cats.get("commitment")) if v]
        desc = item.get("descriptionPlain") or strip_html(item.get("description", ""))
        jobs.append(
            JobPosting(
                title=item.get("text", "").strip(),
                company=slug.replace("-", " ").title(),
                url=item.get("hostedUrl", "").strip(),
                source="Lever",
                location=loc or "Unspecified",
                description=desc[:2000],
                posted_at=parse_datetime(item.get("createdAt")),
                remote=is_remote,
                tags=tags,
                job_type=str(cats.get("commitment") or ""),
                external_id=f"lever:{slug}:{item.get('id', '')}",
            )
        )
    return jobs


def _fetch_single_ashby(session: requests.Session, slug: str) -> list[JobPosting]:
    data = fetch_json(session, ASHBY_API.format(slug=slug), timeout=15)
    jobs: list[JobPosting] = []
    for item in data.get("jobs", []):
        if item.get("isListed") is False:
            continue
        loc = str(item.get("location") or "").strip()
        workplace = str(item.get("workplaceType") or "").lower()
        is_remote = bool(item.get("isRemote")) or workplace == "remote" or "remote" in loc.lower()
        tags = [str(v) for v in (item.get("team"), item.get("department"), item.get("employmentType")) if v]
        desc = item.get("descriptionPlain") or strip_html(item.get("descriptionHtml", ""))
        jobs.append(
            JobPosting(
                title=str(item.get("title") or "").strip(),
                company=slug.replace("-", " ").title(),
                url=str(item.get("jobUrl") or item.get("applyUrl") or "").strip(),
                source="Ashby",
                location=loc or ("Remote" if is_remote else "Unspecified"),
                description=desc[:2000],
                posted_at=parse_datetime(item.get("publishedAt")),
                remote=is_remote,
                tags=tags,
                job_type=str(item.get("employmentType") or ""),
                external_id=f"ashby:{slug}:{item.get('id', '')}",
            )
        )
    return jobs


def fetch_greenhouse_boards(session: requests.Session, slugs: list[str]) -> list[JobPosting]:
    """Fetch public Greenhouse boards concurrently; skip unavailable slugs cleanly."""
    if not slugs:
        return []
    results: list[JobPosting] = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(_fetch_single_greenhouse, session, slug): slug for slug in slugs}
        for future in as_completed(futures):
            slug = futures[future]
            try:
                results.extend(future.result())
            except Exception as exc:
                logger.warning("Greenhouse board '%s' skipped: %s", slug, exc)
    return results


def fetch_lever_boards(session: requests.Session, slugs: list[str]) -> list[JobPosting]:
    """Fetch public Lever boards concurrently; skip unavailable slugs cleanly."""
    if not slugs:
        return []
    results: list[JobPosting] = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(_fetch_single_lever, session, slug): slug for slug in slugs}
        for future in as_completed(futures):
            slug = futures[future]
            try:
                results.extend(future.result())
            except Exception as exc:
                logger.warning("Lever board '%s' skipped: %s", slug, exc)
    return results


def fetch_ashby_boards(session: requests.Session, slugs: list[str]) -> list[JobPosting]:
    """Fetch public Ashby boards concurrently; skip unavailable slugs cleanly."""
    if not slugs:
        return []
    results: list[JobPosting] = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(_fetch_single_ashby, session, slug): slug for slug in slugs}
        for future in as_completed(futures):
            slug = futures[future]
            try:
                results.extend(future.result())
            except Exception as exc:
                logger.warning("Ashby board '%s' skipped: %s", slug, exc)
    return results
