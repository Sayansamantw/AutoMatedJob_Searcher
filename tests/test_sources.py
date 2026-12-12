"""Unit tests for job source adapters using mocked HTTP payloads."""

from unittest.mock import MagicMock

from src.sources.arbeitnow import fetch_arbeitnow_jobs
from src.sources.ats_boards import fetch_ashby_boards, fetch_greenhouse_boards, fetch_lever_boards
from src.sources.weworkremotely import fetch_weworkremotely_jobs


def _mock_response(json_data=None, text_data=""):
    resp = MagicMock()
    resp.raise_for_status.return_value = None
    resp.json.return_value = json_data
    resp.text = text_data
    return resp


def test_arbeitnow_parses_visa_and_remote():
    session = MagicMock()
    session.get.side_effect = [
        _mock_response(
            {
                "data": [
                    {
                        "slug": "backend-1",
                        "title": "Junior Python Engineer",
                        "company_name": "EuroTech",
                        "url": "https://arbeitnow.com/job/1",
                        "location": "Berlin, Germany",
                        "description": "<p>Python FastAPI Docker</p>",
                        "created_at": 1730000000,
                        "remote": True,
                        "tags": ["Python", "Visa Sponsorship"],
                        "job_types": ["Full-time"],
                        "visa_sponsorship": True,
                    }
                ]
            }
        ),
        _mock_response({"data": []}),
    ]
    jobs = fetch_arbeitnow_jobs(session, pages=2)
    assert len(jobs) == 1
    assert jobs[0].visa_friendly is True
    assert jobs[0].remote is True
    assert jobs[0].company == "EuroTech"


def test_weworkremotely_rss_parses_company_and_title():
    rss = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0">
      <channel>
        <item>
          <title>Acme Labs: Full-Stack TypeScript Developer</title>
          <link>https://weworkremotely.com/remote-jobs/acme-ts</link>
          <region>Anywhere in the World</region>
          <description>&lt;p&gt;React and Node.js&lt;/p&gt;</description>
          <pubDate>Thu, 10 Dec 2026 10:00:00 +0000</pubDate>
        </item>
      </channel>
    </rss>"""
    session = MagicMock()
    session.get.return_value = _mock_response(text_data=rss)
    jobs = fetch_weworkremotely_jobs(session)
    assert len(jobs) == 1
    assert jobs[0].company == "Acme Labs"
    assert jobs[0].title == "Full-Stack TypeScript Developer"


def test_greenhouse_and_lever_skip_bad_boards_gracefully():
    session = MagicMock()

    def fake_get(url, **kwargs):
        if "goodco" in url:
            return _mock_response(
                {
                    "jobs": [
                        {
                            "id": 42,
                            "title": "Software Engineer Intern",
                            "absolute_url": "https://boards.greenhouse.io/goodco/jobs/42",
                            "location": {"name": "Remote - India"},
                            "content": "<p>Python and AI</p>",
                            "updated_at": "2026-12-10T12:00:00Z",
                            "departments": [{"name": "Engineering"}],
                        }
                    ]
                }
            )
        if "leverco" in url:
            return _mock_response(
                [
                    {
                        "id": "abc",
                        "text": "AI Engineer",
                        "hostedUrl": "https://jobs.lever.co/leverco/abc",
                        "workplaceType": "remote",
                        "categories": {"location": "Remote", "team": "AI"},
                        "descriptionPlain": "LLM and RAG systems",
                        "createdAt": 1730000000000,
                    }
                ]
            )
        if "ashbyco" in url:
            return _mock_response(
                {
                    "jobs": [
                        {
                            "id": "ash-1",
                            "title": "Agentic AI Engineer",
                            "jobUrl": "https://jobs.ashbyhq.com/ashbyco/ash-1",
                            "location": "Remote",
                            "isRemote": True,
                            "isListed": True,
                            "team": "AI",
                            "employmentType": "FullTime",
                            "descriptionPlain": "Python, LangGraph, MCP",
                            "publishedAt": "2026-12-10T12:00:00Z",
                        }
                    ]
                }
            )
        raise RuntimeError("404 Not Found")

    session.get.side_effect = fake_get
    gh = fetch_greenhouse_boards(session, ["goodco", "missingco"])
    lv = fetch_lever_boards(session, ["leverco", "missing"])
    ab = fetch_ashby_boards(session, ["ashbyco", "missing"])
    assert len(gh) == 1 and gh[0].title == "Software Engineer Intern"
    assert len(lv) == 1 and lv[0].title == "AI Engineer"
    assert len(ab) == 1 and ab[0].title == "Agentic AI Engineer"
