"""Unit tests for seen-jobs deduplication store and retention pruning."""

from datetime import datetime, timedelta, timezone

from src.models import JobPosting, ScoredJob
from src.storage.state import SeenJobsStore


def test_store_persists_filters_and_prunes(tmp_path):
    state_file = tmp_path / "seen_jobs.json"
    store = SeenJobsStore.load(state_file)

    job_new = ScoredJob(
        job=JobPosting(
            title="SDE Intern",
            company="Alpha",
            url="https://example.com/alpha",
            source="Remotive",
        ),
        score=85,
        category="SDE & Entry-Level",
    )
    store.mark_sent([job_new])
    store.record_run(total_fetched=10, matched_count=3, sent_count=1, sources={"Remotive": 10})
    store.save()

    reloaded = SeenJobsStore.load(state_file)
    assert reloaded.filter_unseen([job_new]) == []
    assert len(reloaded.runs) == 1

    # Inject an expired entry older than 45 days and verify pruning
    old_date = (datetime.now(timezone.utc) - timedelta(days=60)).isoformat()
    reloaded.seen["expired_id"] = {"title": "Old Job", "sent_at": old_date}
    removed = reloaded.prune(retention_days=45)
    assert removed == 1
    assert "expired_id" not in reloaded.seen
    assert job_new.job.canonical_id in reloaded.seen
