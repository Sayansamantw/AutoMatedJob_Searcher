"""JSON-backed seen-jobs deduplication state with automatic retention pruning."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable

from src.models import ScoredJob


@dataclass
class SeenJobsStore:
    """Tracks previously notified job IDs so daily digests only contain fresh listings."""

    path: Path
    seen: dict[str, dict[str, str]] = field(default_factory=dict)
    runs: list[dict[str, object]] = field(default_factory=list)

    @classmethod
    def load(cls, path: Path) -> "SeenJobsStore":
        """Load state from JSON file, or initialize an empty store if missing."""
        if not path.exists():
            return cls(path=path)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return cls(
                path=path,
                seen=dict(data.get("seen", {})),
                runs=list(data.get("runs", [])),
            )
        except Exception:
            return cls(path=path)

    def is_seen(self, canonical_id: str) -> bool:
        """Return True if this job ID was already sent in a previous digest."""
        return canonical_id in self.seen

    def filter_unseen(self, scored_jobs: Iterable[ScoredJob]) -> list[ScoredJob]:
        """Return only jobs not yet recorded in the store."""
        return [sj for sj in scored_jobs if not self.is_seen(sj.job.canonical_id)]

    def mark_sent(self, scored_jobs: Iterable[ScoredJob]) -> None:
        """Record newly sent jobs with UTC timestamp."""
        now_iso = datetime.now(timezone.utc).isoformat()
        for sj in scored_jobs:
            self.seen[sj.job.canonical_id] = {
                "title": sj.job.title,
                "company": sj.job.company,
                "source": sj.job.source,
                "url": sj.job.url,
                "sent_at": now_iso,
            }

    def record_run(
        self,
        total_fetched: int,
        matched_count: int,
        sent_count: int,
        sources: dict[str, int],
    ) -> None:
        """Append run telemetry (keeps latest 30 runs)."""
        self.runs.append(
            {
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "total_fetched": total_fetched,
                "matched_count": matched_count,
                "sent_count": sent_count,
                "sources": sources,
            }
        )
        self.runs = self.runs[-30:]

    def prune(self, retention_days: int = 45) -> int:
        """Remove entries older than retention_days and return count removed."""
        cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
        removed = 0
        kept: dict[str, dict[str, str]] = {}
        for job_id, meta in self.seen.items():
            sent_raw = meta.get("sent_at", "")
            keep = True
            if sent_raw:
                try:
                    dt = datetime.fromisoformat(sent_raw.replace("Z", "+00:00"))
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=timezone.utc)
                    if dt < cutoff:
                        keep = False
                except ValueError:
                    keep = True
            if keep:
                kept[job_id] = meta
            else:
                removed += 1
        self.seen = kept
        return removed

    def save(self) -> None:
        """Persist state atomically to disk."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "updated_at_utc": datetime.now(timezone.utc).isoformat(),
            "seen": self.seen,
            "runs": self.runs,
        }
        self.path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
