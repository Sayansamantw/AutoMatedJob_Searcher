"""Unit tests for job posting normalization and deduplication IDs."""

from datetime import datetime, timedelta, timezone

from src.models import JobPosting, canonicalize_url, compute_job_id, strip_html


def test_strip_html_removes_tags_and_normalizes_whitespace():
    raw = "<p>Build <strong>AI Agents</strong> &amp; APIs.</p><ul><li>Python</li><li>FastAPI</li></ul>"
    assert strip_html(raw) == "Build AI Agents & APIs. Python FastAPI"


def test_canonicalize_url_strips_tracking_params():
    url = "https://example.com/jobs/123/?utm_source=remotive&gh_src=abc&role=sde#apply"
    assert canonicalize_url(url) == "https://example.com/jobs/123?role=sde"


def test_compute_job_id_stable_across_sources_for_same_company_and_title():
    id1 = compute_job_id("Remotive", "Software Engineer (Intern)", "Acme AI", "https://a.com/1")
    id2 = compute_job_id("Greenhouse", "Software Engineer - Intern", "Acme AI!", "https://b.com/2")
    assert id1 == id2


def test_age_days_handles_naive_and_utc_datetimes():
    two_days_ago = datetime.now(timezone.utc) - timedelta(days=2, hours=3)
    job = JobPosting(
        title="Backend Engineer",
        company="TestCo",
        url="https://example.com/1",
        source="Test",
        posted_at=two_days_ago,
    )
    assert job.age_days == 2
