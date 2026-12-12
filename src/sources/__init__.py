"""Concurrent job aggregator across all enabled public sources."""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable

from src.config import ProfileConfig, RuntimeSecrets
from src.models import JobPosting
from src.sources.adzuna import fetch_adzuna_jobs
from src.sources.arbeitnow import fetch_arbeitnow_jobs
from src.sources.ats_boards import fetch_ashby_boards, fetch_greenhouse_boards, fetch_lever_boards
from src.sources.base import build_session
from src.sources.himalayas import fetch_himalayas_jobs
from src.sources.jobicy import fetch_jobicy_jobs
from src.sources.remoteok import fetch_remoteok_jobs
from src.sources.remotive import fetch_remotive_jobs
from src.sources.themuse import fetch_themuse_jobs
from src.sources.weworkremotely import fetch_weworkremotely_jobs

logger = logging.getLogger(__name__)


def fetch_all_jobs(
    profile: ProfileConfig,
    secrets: RuntimeSecrets,
) -> tuple[list[JobPosting], dict[str, int]]:
    """Fetch postings concurrently from all enabled sources.

    Returns (deduplicated_raw_postings, per_source_counts).
    """
    enabled = set(profile.enabled_sources)
    session = build_session()

    tasks: dict[str, Callable[[], list[JobPosting]]] = {}
    if "remotive" in enabled:
        tasks["Remotive"] = lambda: fetch_remotive_jobs(session)
    if "arbeitnow" in enabled:
        tasks["Arbeitnow"] = lambda: fetch_arbeitnow_jobs(session)
    if "jobicy" in enabled:
        tasks["Jobicy"] = lambda: fetch_jobicy_jobs(session)
    if "himalayas" in enabled:
        tasks["Himalayas"] = lambda: fetch_himalayas_jobs(session)
    if "remoteok" in enabled:
        tasks["RemoteOK"] = lambda: fetch_remoteok_jobs(session)
    if "themuse" in enabled:
        tasks["TheMuse"] = lambda: fetch_themuse_jobs(session)
    if "weworkremotely" in enabled:
        tasks["WeWorkRemotely"] = lambda: fetch_weworkremotely_jobs(session)
    if "greenhouse" in enabled:
        gh_slugs = list(profile.sources.get("greenhouse_boards", []))
        tasks["Greenhouse"] = lambda: fetch_greenhouse_boards(session, gh_slugs)
    if "lever" in enabled:
        lever_slugs = list(profile.sources.get("lever_boards", []))
        tasks["Lever"] = lambda: fetch_lever_boards(session, lever_slugs)
    if "ashby" in enabled:
        ashby_slugs = list(profile.sources.get("ashby_boards", []))
        tasks["Ashby"] = lambda: fetch_ashby_boards(session, ashby_slugs)
    if "adzuna" in enabled:
        tasks["Adzuna"] = lambda: fetch_adzuna_jobs(
            session, secrets.adzuna_app_id, secrets.adzuna_app_key
        )

    raw_jobs: list[JobPosting] = []
    source_counts: dict[str, int] = {}

    with ThreadPoolExecutor(max_workers=6) as pool:
        future_map = {pool.submit(fn): name for name, fn in tasks.items()}
        for future in as_completed(future_map):
            name = future_map[future]
            try:
                jobs = future.result()
                source_counts[name] = len(jobs)
                raw_jobs.extend(jobs)
                logger.info("Source %-14s -> %d jobs fetched", name, len(jobs))
            except Exception as exc:
                source_counts[name] = 0
                logger.warning("Source %-14s failed: %s", name, exc)

    # In-run deduplication by canonical_id (keeps richer description if duplicate)
    deduped: dict[str, JobPosting] = {}
    for job in raw_jobs:
        if not job.title or not job.url:
            continue
        cid = job.canonical_id
        existing = deduped.get(cid)
        if existing is None or len(job.description) > len(existing.description):
            deduped[cid] = job

    return list(deduped.values()), source_counts
