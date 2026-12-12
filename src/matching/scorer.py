"""Deterministic multi-factor job scoring and filtering."""

from __future__ import annotations

import re
from typing import Iterable

from src.config import ProfileConfig
from src.models import JobPosting, ScoredJob

HIGH_EXPERIENCE_RE = re.compile(r"\b(?:[5-9]|1[0-5])\+?\s*(?:years?|yrs?)\b", re.IGNORECASE)


def _contains_term(text: str, term: str) -> bool:
    """Match a keyword safely using token boundaries where appropriate."""
    t = term.strip().lower()
    if not t:
        return False
    escaped = re.escape(t)
    # Use non-alphanumeric boundaries so 'c++', 'next.js', 'go', 'ai' match cleanly
    pattern = rf"(?<![a-z0-9]){escaped}(?![a-z0-9])"
    return bool(re.search(pattern, text, re.IGNORECASE))


def _any_term(text: str, terms: Iterable[str]) -> list[str]:
    """Return all matching terms found in text."""
    return [term for term in terms if _contains_term(text, term)]


def score_job(job: JobPosting, profile: ProfileConfig) -> ScoredJob | None:
    """Evaluate a job posting against the candidate profile.

    Returns None if the job fails hard filters (too old, senior-only, or non-tech).
    """
    age = job.age_days
    if age is not None and age > profile.max_age_days:
        return None

    title_lower = job.title.lower()
    tags_text = " ".join(job.tags).lower()
    desc_lower = job.description.lower()
    loc_lower = job.location.lower()
    combined = f"{title_lower} {tags_text} {desc_lower}"

    exclude_titles = profile.filters.get("exclude_title_keywords", [])
    if any(kw.lower() in title_lower for kw in exclude_titles):
        return None

    exclude_non_tech = profile.filters.get("exclude_non_tech_keywords", [])
    if any(kw.lower() in title_lower for kw in exclude_non_tech):
        return None

    if HIGH_EXPERIENCE_RE.search(title_lower):
        return None

    # 1. Role category & title relevance (up to 45 points)
    best_category = "Software & Tech"
    best_role_score = 0
    role_reason = ""

    for category, keywords in profile.target_roles.items():
        title_hits = _any_term(title_lower, keywords)
        tag_desc_hits = _any_term(f"{tags_text} {desc_lower}", keywords)
        cat_score = 0
        if title_hits:
            cat_score = 35 + min(10, (len(title_hits) - 1) * 5)
        elif tag_desc_hits:
            cat_score = 18 + min(8, (len(tag_desc_hits) - 1) * 4)

        if cat_score > best_role_score:
            best_role_score = cat_score
            best_category = category
            hit_list = title_hits or tag_desc_hits
            role_reason = f"Role match: {', '.join(hit_list[:2])}"

    if best_role_score == 0:
        return None

    score = best_role_score
    reasons: list[str] = []
    if role_reason:
        reasons.append(role_reason)

    # 2. Skills match (up to 30 points)
    all_skills: list[str] = []
    for group_skills in profile.skills.values():
        all_skills.extend(group_skills)

    matched_skills = _any_term(f"{title_lower} {tags_text} {desc_lower}", all_skills)
    # Deduplicate preserving order
    matched_skills = list(dict.fromkeys(matched_skills))
    if matched_skills:
        skill_pts = min(30, len(matched_skills) * 4)
        score += skill_pts
        reasons.append(f"Skills ({len(matched_skills)}): {', '.join(matched_skills[:5])}")

    # 3. Junior / Intern / New-Grad fit (up to 15 points)
    junior_kws = profile.filters.get("junior_boost_keywords", [])
    junior_title_hits = _any_term(f"{title_lower} {tags_text} {job.job_type.lower()}", junior_kws)
    junior_desc_hits = _any_term(desc_lower, junior_kws)
    if junior_title_hits:
        score += 15
        reasons.append(f"Early-career friendly ({junior_title_hits[0]})")
    elif junior_desc_hits:
        score += 8
        reasons.append(f"Mentions {junior_desc_hits[0]}")

    # Penalize descriptions explicitly requiring 5+ years when not intern/junior
    if not junior_title_hits and HIGH_EXPERIENCE_RE.search(desc_lower):
        score -= 22

    # 4. Location & remote/visa match (up to 15 points)
    remote_kws = profile.locations.get("remote_keywords", [])
    india_kws = profile.locations.get("india_keywords", [])
    us_eu_kws = profile.locations.get("us_eu_visa_keywords", [])

    loc_blob = f"{loc_lower} {title_lower} {tags_text}"
    if _any_term(loc_blob, india_kws):
        score += 15
        reasons.append("India location match")
    elif job.remote or _any_term(loc_blob, remote_kws):
        score += 12
        reasons.append("Remote friendly")
    elif job.visa_friendly or _any_term(f"{loc_blob} {combined[:600]}", us_eu_kws):
        score += 10
        reasons.append("US/EU/Visa match")

    # 5. Recency bonus (up to 5 points)
    if age is not None:
        if age <= 1:
            score += 5
            reasons.append("Posted today/yesterday")
        elif age <= 3:
            score += 3
        elif age <= 7:
            score += 1

    final_score = max(0, min(100, score))
    if final_score < profile.min_match_score:
        return None

    return ScoredJob(
        job=job,
        score=final_score,
        category=best_category,
        matched_skills=matched_skills[:8],
        reasons=reasons,
    )


def rank_jobs(jobs: list[JobPosting], profile: ProfileConfig) -> list[ScoredJob]:
    """Score, filter, and sort jobs by descending relevance and recency."""
    scored: list[ScoredJob] = []
    for job in jobs:
        result = score_job(job, profile)
        if result is not None:
            scored.append(result)

    scored.sort(
        key=lambda sj: (
            sj.score,
            -(sj.job.age_days if sj.job.age_days is not None else 99),
        ),
        reverse=True,
    )
    return scored
