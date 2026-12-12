"""Main entry point for the automated job search & email digest pipeline."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from src.config import PROJECT_ROOT, RuntimeSecrets, load_profile
from src.matching.llm_ranker import enrich_with_gemini
from src.matching.scorer import rank_jobs
from src.notifier.email_sender import send_digest_email
from src.notifier.renderer import render_email_subject, render_html_digest, render_plain_text
from src.sources import fetch_all_jobs
from src.storage.state import SeenJobsStore

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("job_radar")


def run_pipeline(
    dry_run: bool = False,
    no_email: bool = False,
    limit: int | None = None,
    profile_path: Path | None = None,
    state_path: Path | None = None,
    docs_path: Path | None = None,
) -> int:
    """Execute one full job search, scoring, deduplication, and notification cycle."""
    profile = load_profile(profile_path)
    secrets = RuntimeSecrets.from_env(fallback_recipient=profile.candidate_email)

    state_file = state_path or (PROJECT_ROOT / "data" / "seen_jobs.json")
    docs_file = docs_path or (PROJECT_ROOT / "docs" / "index.html")
    store = SeenJobsStore.load(state_file)
    pruned = store.prune(retention_days=int(profile.digest.get("retention_days", 45)))
    if pruned:
        logger.info("Pruned %d expired entries from %s", pruned, state_file)

    raw_jobs, source_counts = fetch_all_jobs(profile, secrets)
    logger.info("Total unique raw jobs fetched: %d", len(raw_jobs))

    ranked = rank_jobs(raw_jobs, profile)
    logger.info("Jobs matching profile criteria: %d", len(ranked))

    unseen = store.filter_unseen(ranked)
    max_items = limit if limit is not None else profile.max_jobs_per_email
    selected = unseen[:max_items]
    logger.info("New unseen jobs selected for digest: %d", len(selected))

    if selected and secrets.gemini_api_key:
        selected = enrich_with_gemini(selected, profile, secrets.gemini_api_key)

    subject = render_email_subject(
        profile.digest.get("subject_prefix", "[Job Radar]"),
        selected,
    )
    html_email = render_html_digest(
        profile.candidate_name,
        selected,
        total_fetched=len(raw_jobs),
        source_counts=source_counts,
        standalone_page=False,
    )
    text_email = render_plain_text(
        profile.candidate_name,
        selected,
        total_fetched=len(raw_jobs),
        source_counts=source_counts,
    )

    # Always refresh static archive page (for GitHub Pages / local preview)
    docs_file.parent.mkdir(parents=True, exist_ok=True)
    docs_html = render_html_digest(
        profile.candidate_name,
        selected if selected else ranked[:max_items],
        total_fetched=len(raw_jobs),
        source_counts=source_counts,
        standalone_page=True,
    )
    docs_file.write_text(docs_html, encoding="utf-8")
    logger.info("Updated static digest page: %s", docs_file)

    send_when_empty = bool(profile.digest.get("send_when_empty", True))
    should_send = bool(selected) or send_when_empty

    if dry_run or no_email:
        logger.info(
            "Skipping email delivery (%s). Subject would be: %s",
            "dry-run" if dry_run else "--no-email",
            subject,
        )
        preview_path = PROJECT_ROOT / "data" / "latest_preview.html"
        preview_path.parent.mkdir(parents=True, exist_ok=True)
        preview_path.write_text(html_email, encoding="utf-8")
        logger.info("Wrote email preview to %s", preview_path)
    elif should_send:
        provider = send_digest_email(secrets, subject, html_email, text_email)
        logger.info("Successfully delivered digest via %s", provider)
        store.mark_sent(selected)
    else:
        logger.info("No new matches and send_when_empty=false; skipping email.")

    if not dry_run:
        store.record_run(
            total_fetched=len(raw_jobs),
            matched_count=len(ranked),
            sent_count=len(selected) if (not no_email and should_send) else 0,
            sources=source_counts,
        )
        store.save()
        logger.info("Saved updated state to %s", state_file)

    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Automated Job Search & Email Pipeline")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch and score jobs without sending email or mutating seen_jobs.json.",
    )
    parser.add_argument(
        "--no-email",
        action="store_true",
        help="Run pipeline and update docs/state without sending email.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Override max jobs included in the digest.",
    )
    args = parser.parse_args(argv)
    return run_pipeline(dry_run=args.dry_run, no_email=args.no_email, limit=args.limit)


if __name__ == "__main__":
    sys.exit(main())
