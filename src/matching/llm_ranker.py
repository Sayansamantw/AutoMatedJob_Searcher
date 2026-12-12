"""Optional Gemini API ranker/summarizer for top job matches."""

from __future__ import annotations

import json
import logging

import requests

from src.config import ProfileConfig
from src.models import ScoredJob

logger = logging.getLogger(__name__)

GEMINI_ENDPOINT = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    "gemini-2.5-flash:generateContent"
)


def enrich_with_gemini(
    scored_jobs: list[ScoredJob],
    profile: ProfileConfig,
    api_key: str,
    max_items: int = 15,
) -> list[ScoredJob]:
    """Add crisp 1-sentence fit summaries via Gemini when GEMINI_API_KEY is set.

    Fails open: if api_key is absent or the API errors, returns scored_jobs unchanged.
    """
    if not api_key or not scored_jobs:
        return scored_jobs

    candidates = scored_jobs[:max_items]
    payload_items = [
        {
            "idx": idx,
            "title": sj.job.title,
            "company": sj.job.company,
            "location": sj.job.location,
            "skills": sj.matched_skills,
            "snippet": sj.job.description[:350],
        }
        for idx, sj in enumerate(candidates)
    ]

    prompt = (
        f"You are a career assistant for {profile.candidate_name} targeting "
        f"entry-level/intern SDE, AI/Agentic AI Engineer, and Full-Stack/Backend roles.\n"
        "For each job item below, return a JSON array of objects with keys "
        '`idx` (int) and `summary` (max 18 words explaining why it fits and key focus). '
        "Return ONLY valid JSON.\n\n"
        f"Jobs:\n{json.dumps(payload_items, ensure_ascii=False)}"
    )

    try:
        resp = requests.post(
            GEMINI_ENDPOINT,
            params={"key": api_key},
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json"},
            },
            timeout=25,
        )
        resp.raise_for_status()
        data = resp.json()
        raw_text = (
            data.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", "")
        )
        parsed = json.loads(raw_text)
        if isinstance(parsed, list):
            for entry in parsed:
                idx = entry.get("idx")
                summary = str(entry.get("summary", "")).strip()
                if isinstance(idx, int) and 0 <= idx < len(candidates) and summary:
                    candidates[idx].ai_summary = summary
        logger.info("Gemini enriched %d top job matches.", len(candidates))
    except Exception as exc:
        logger.warning("Gemini enrichment skipped due to error: %s", exc)

    return scored_jobs
