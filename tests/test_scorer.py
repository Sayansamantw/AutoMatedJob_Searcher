"""Unit tests for job scoring, seniority exclusion, and skill boundaries."""

from datetime import datetime, timezone

from src.config import load_profile
from src.models import JobPosting
from src.matching.scorer import rank_jobs, score_job


def test_entry_level_ai_job_scores_high():
    profile = load_profile()
    job = JobPosting(
        title="Junior AI Engineer (LLM & Agents)",
        company="StartupAI",
        url="https://example.com/ai-1",
        source="Remotive",
        location="Remote - India / Global",
        description="Build RAG pipelines and agentic AI workflows using Python, LangGraph, FastAPI, Docker, and SQL.",
        posted_at=datetime.now(timezone.utc),
        remote=True,
    )
    scored = score_job(job, profile)
    assert scored is not None
    assert scored.score >= 80
    assert scored.category == "AI & Agentic AI"
    assert "python" in scored.matched_skills
    assert "langgraph" in scored.matched_skills


def test_senior_and_staff_titles_are_filtered_out():
    profile = load_profile()
    senior_job = JobPosting(
        title="Senior Staff Software Engineer",
        company="BigCo",
        url="https://example.com/sr",
        source="Greenhouse",
        location="Remote",
        description="Python, FastAPI, Kubernetes, 10+ years experience required.",
        posted_at=datetime.now(timezone.utc),
        remote=True,
    )
    assert score_job(senior_job, profile) is None


def test_non_tech_job_is_filtered_out():
    profile = load_profile()
    sales_job = JobPosting(
        title="Account Executive",
        company="SalesCo",
        url="https://example.com/sales",
        source="TheMuse",
        location="Remote",
        description="B2B SaaS sales role.",
        posted_at=datetime.now(timezone.utc),
        remote=True,
    )
    assert score_job(sales_job, profile) is None


def test_rank_jobs_sorts_by_descending_score():
    profile = load_profile()
    now = datetime.now(timezone.utc)
    weak = JobPosting(
        title="Backend Developer",
        company="CoA",
        url="https://example.com/a",
        source="Test",
        location="Onsite Tokyo",
        description="Maintain internal services.",
        posted_at=now,
    )
    strong = JobPosting(
        title="Software Engineer Intern",
        company="CoB",
        url="https://example.com/b",
        source="Test",
        location="Bengaluru, India",
        description="Python, TypeScript, React, Node.js, PostgreSQL, Docker, REST API.",
        posted_at=now,
    )
    ranked = rank_jobs([weak, strong], profile)
    assert len(ranked) >= 1
    assert ranked[0].job.company == "CoB"
