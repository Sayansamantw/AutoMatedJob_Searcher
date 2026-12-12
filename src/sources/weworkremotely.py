"""WeWorkRemotely RSS feed adapter."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import requests

from src.models import JobPosting, strip_html
from src.sources.base import fetch_text, parse_datetime

WWR_FEEDS = (
    "https://weworkremotely.com/categories/remote-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-back-end-programming-jobs.rss",
    "https://weworkremotely.com/categories/remote-full-stack-programming-jobs.rss",
)


def fetch_weworkremotely_jobs(session: requests.Session) -> list[JobPosting]:
    """Fetch remote programming postings from WeWorkRemotely RSS feeds."""
    postings: list[JobPosting] = []
    seen_links: set[str] = set()

    for feed_url in WWR_FEEDS:
        xml_text = fetch_text(session, feed_url)
        root = ET.fromstring(xml_text)
        for item in root.findall("./channel/item"):
            raw_title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            if not raw_title or not link or link in seen_links:
                continue
            seen_links.add(link)

            if ":" in raw_title:
                company, _, title = raw_title.partition(":")
            else:
                company, title = "Unknown", raw_title

            region = (item.findtext("region") or "Remote").strip()
            description = strip_html(item.findtext("description") or "")[:2000]
            pub_date = parse_datetime(item.findtext("pubDate"))
            postings.append(
                JobPosting(
                    title=title.strip(),
                    company=company.strip(),
                    url=link,
                    source="WeWorkRemotely",
                    location=region or "Remote",
                    description=description,
                    posted_at=pub_date,
                    remote=True,
                    tags=["remote", "programming"],
                    external_id=link,
                )
            )
    return postings
