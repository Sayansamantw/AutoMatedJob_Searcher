"""Configuration loader for profile settings and environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PROFILE_PATH = PROJECT_ROOT / "config" / "profile.yaml"


def load_dotenv_file(env_path: Path | None = None) -> None:
    """Load simple KEY=VALUE pairs from .env if present without overriding env vars."""
    path = env_path or (PROJECT_ROOT / ".env")
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass(slots=True)
class RuntimeSecrets:
    """Optional and required credentials read from environment variables."""

    smtp_email: str = ""
    smtp_app_password: str = ""
    recipient_email: str = ""
    resend_api_key: str = ""
    resend_from: str = "Job Radar <onboarding@resend.dev>"
    gemini_api_key: str = ""
    adzuna_app_id: str = ""
    adzuna_app_key: str = ""

    @classmethod
    def from_env(cls, fallback_recipient: str = "") -> "RuntimeSecrets":
        """Read runtime secrets from environment variables."""
        load_dotenv_file()
        smtp_email = os.getenv("SMTP_EMAIL", "").strip()
        recipient = os.getenv("RECIPIENT_EMAIL", "").strip() or fallback_recipient or smtp_email
        return cls(
            smtp_email=smtp_email,
            smtp_app_password=os.getenv("SMTP_APP_PASSWORD", "").strip(),
            recipient_email=recipient,
            resend_api_key=os.getenv("RESEND_API_KEY", "").strip(),
            resend_from=os.getenv("RESEND_FROM", "Job Radar <onboarding@resend.dev>").strip(),
            gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            adzuna_app_id=os.getenv("ADZUNA_APP_ID", "").strip(),
            adzuna_app_key=os.getenv("ADZUNA_APP_KEY", "").strip(),
        )


@dataclass(slots=True)
class ProfileConfig:
    """Typed wrapper around config/profile.yaml."""

    candidate_name: str
    candidate_email: str
    experience_level: str
    target_roles: dict[str, list[str]]
    skills: dict[str, list[str]]
    locations: dict[str, list[str]]
    filters: dict[str, Any]
    sources: dict[str, Any]
    digest: dict[str, Any] = field(default_factory=dict)

    @property
    def max_age_days(self) -> int:
        return int(self.filters.get("max_age_days", 14))

    @property
    def min_match_score(self) -> int:
        return int(self.filters.get("min_match_score", 35))

    @property
    def max_jobs_per_email(self) -> int:
        return int(self.filters.get("max_jobs_per_email", 25))

    @property
    def enabled_sources(self) -> list[str]:
        return [s.lower() for s in self.sources.get("enabled", [])]


def load_profile(path: Path | None = None) -> ProfileConfig:
    """Load and validate profile.yaml into a ProfileConfig object."""
    profile_path = path or DEFAULT_PROFILE_PATH
    raw = yaml.safe_load(profile_path.read_text(encoding="utf-8")) or {}
    candidate = raw.get("candidate", {})
    return ProfileConfig(
        candidate_name=candidate.get("name", "Candidate"),
        candidate_email=candidate.get("email", ""),
        experience_level=candidate.get("experience_level", "entry_and_intern"),
        target_roles=raw.get("target_roles", {}),
        skills=raw.get("skills", {}),
        locations=raw.get("locations", {}),
        filters=raw.get("filters", {}),
        sources=raw.get("sources", {}),
        digest=raw.get("digest", {}),
    )
