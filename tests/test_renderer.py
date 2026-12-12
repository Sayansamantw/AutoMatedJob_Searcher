"""Unit tests for HTML and plain-text digest rendering."""

from datetime import datetime, timezone

from src.models import JobPosting, ScoredJob
from src.notifier.renderer import render_email_subject, render_html_digest, render_plain_text


def test_renderer_outputs_escaped_html_and_plain_text():
    sj = ScoredJob(
        job=JobPosting(
            title="AI & Backend Engineer <Intern>",
            company="OpenLab",
            url="https://example.com/apply?a=1&b=2",
            source="Greenhouse",
            location="Remote (Global)",
            posted_at=datetime.now(timezone.utc),
            visa_friendly=True,
        ),
        score=88,
        category="AI & Agentic AI",
        matched_skills=["python", "fastapi", "llm"],
        ai_summary="Strong match for Python and LLM agent development.",
    )
    subject = render_email_subject("[Job Radar]", [sj])
    assert "1 new matched jobs" in subject

    html_out = render_html_digest("Sayan", [sj], total_fetched=120, source_counts={"Greenhouse": 120})
    assert "AI &amp; Backend Engineer &lt;Intern&gt;" in html_out
    assert "88% Match" in html_out
    assert "Visa Friendly" in html_out
    assert "Strong match for Python and LLM agent development." in html_out

    text_out = render_plain_text("Sayan", [sj], total_fetched=120, source_counts={"Greenhouse": 120})
    assert "[88%] AI & Backend Engineer <Intern> — OpenLab" in text_out
    assert "https://example.com/apply?a=1&b=2" in text_out
