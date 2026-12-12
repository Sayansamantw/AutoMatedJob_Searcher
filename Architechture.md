# Automated Job Radar — Architecture, Pipelines & Workflows Guide

This document explains how **Automated Job Radar** is built, how data flows through every stage of the pipeline, how GitHub Actions automates it, and how local runs and email delivery work.

---

## 1. End-to-End Pipeline Architecture

Every execution of `python -m src.main` runs a deterministic 6-stage pipeline orchestrated by `run_pipeline()` in `src/main.py`:

```mermaid
flowchart TD
    A["Trigger: GitHub Actions (cron / workflow_dispatch) or Local CLI"] --> B["Load Config & Secrets (config/profile.yaml + .env / env vars)"]
    B --> C["Load & Prune State (data/seen_jobs.json, retention_days=45)"]
    C --> D["Stage 1: Concurrent Job Fetch (10 enabled sources, 6 workers)"]
    D --> E["In-Run Deduplication (canonical_id = SHA-256 hash)"]
    E --> F["Stage 2: Hard Filters & Multi-Factor Scoring (0-100 pts)"]
    F --> G["Stage 3: Filter Unseen Jobs & Slice Top N (max_jobs_per_email=25)"]
    G --> H{"GEMINI_API_KEY set?"}
    H -- Yes --> I["Stage 4: Gemini 2.5 Flash Fit Summaries (top 15, fail-open)"]
    H -- No --> J["Stage 5: Render Subject, HTML Email, Plain Text & docs/index.html"]
    I --> J
    J --> K{"--dry-run or --no-email?"}
    K -- Yes --> L["Write data/latest_preview.html (Skip Email)"]
    K -- No --> M["Stage 6: Send Email (Gmail SMTP SSL or Resend API)"]
    M --> N["Mark Sent Jobs & Save data/seen_jobs.json"]
    L --> O{"--dry-run?"}
    O -- No --> N
    O -- Yes --> P["Exit Without Mutating State"]
    N --> Q["GitHub Actions: Commit & Push data/seen_jobs.json + docs/index.html"]
```

---

## 2. Repository Structure & Module Responsibilities

| Path | Role |
| --- | --- |
| `src/main.py` | CLI entrypoint (`--dry-run`, `--no-email`, `--limit`) and `run_pipeline()` orchestrator |
| `src/config.py` | Loads `config/profile.yaml` (`ProfileConfig`), parses `.env`, and reads `RuntimeSecrets` |
| `src/models.py` | Core dataclasses (`JobPosting`, `ScoredJob`), HTML stripping, URL canonicalization, `compute_job_id()` |
| `src/sources/__init__.py` | `fetch_all_jobs()` concurrent aggregator (`ThreadPoolExecutor(max_workers=6)`) |
| `src/sources/base.py` | Shared `requests.Session` with retry/backoff (`build_session`), `fetch_json`, `fetch_text`, `parse_datetime` |
| `src/sources/*.py` | Individual public job board & ATS adapters (`remotive`, `arbeitnow`, `jobicy`, `himalayas`, `remoteok`, `weworkremotely`, `themuse`, `ats_boards`, `adzuna`) |
| `src/matching/scorer.py` | Deterministic hard filters and 0–100 multi-factor scoring (`score_job`, `rank_jobs`) |
| `src/matching/llm_ranker.py` | Optional Gemini `gemini-2.5-flash` 1-sentence fit summary generator (`enrich_with_gemini`) |
| `src/storage/state.py` | `SeenJobsStore` JSON persistence (`data/seen_jobs.json`), 45-day pruning, last-30-runs telemetry |
| `src/notifier/renderer.py` | Builds email subject, plain-text fallback, responsive HTML digest, and `docs/index.html` |
| `src/notifier/email_sender.py` | Sends multipart email via Gmail SMTP SSL (`465`) or Resend REST API (`send_digest_email`) |
| `config/profile.yaml` | Candidate identity, target roles, skills, locations, filters, enabled sources/boards, digest settings |
| `.github/workflows/job-search.yml` | Scheduled & manual GitHub Actions pipeline that runs `src.main` and commits state updates |
| `.github/workflows/ci.yml` | Automated `pytest -v` CI check on pushes and pull requests to `main` / `master` |
| `tests/` | Unit test suite (15 tests across 6 files) |

---

## 3. Configuration & Secrets Resolution

1. **Profile (`config/profile.yaml`)** — Loaded via `load_profile()` into `ProfileConfig`:
   - `candidate`: `name`, `email`, `experience_level` (`entry_and_intern`).
   - `target_roles`: Categorized role titles (`SDE & Entry-Level`, `AI & Agentic AI`, `Full-Stack & Backend`).
   - `skills`: Token groups (`core`, `ai_ml`, `web_backend`, `infra_tools`).
   - `locations`: `remote_keywords`, `india_keywords`, `us_eu_visa_keywords`.
   - `filters`: `junior_boost_keywords`, `exclude_title_keywords`, `exclude_non_tech_keywords`, `max_age_days` (`14`), `min_match_score` (`35`), `max_jobs_per_email` (`25`).
   - `sources`: `enabled` list plus company slugs for `greenhouse_boards`, `lever_boards`, and `ashby_boards`.
   - `digest`: `subject_prefix` (`[Job Radar]`), `send_when_empty` (`true`), `retention_days` (`45`).

2. **Secrets (`RuntimeSecrets.from_env()` in `src/config.py`)**:
   - First calls `load_dotenv_file()`, which reads `.env` at the project root **without overriding** existing OS environment variables (so GitHub Actions Secrets or shell variables always take precedence over `.env`).
   - `.env` is excluded in `.gitignore` so secrets are never committed; `.env.example` holds placeholder templates only.
   - `RECIPIENT_EMAIL` falls back to `candidate.email` in `config/profile.yaml`, and then to `SMTP_EMAIL`.

---

## 4. Pipeline Stage Details

### Stage 1: Concurrent Job Aggregation (`src/sources/`)
`fetch_all_jobs()` builds a shared `requests.Session` via `build_session(timeout_retries=2)` (retrying `GET` on HTTP `429, 500, 502, 503, 504` with `backoff_factor=0.6`) and executes all enabled adapters in a `ThreadPoolExecutor(max_workers=6)`. Each adapter normalizes postings into `JobPosting` objects with HTML stripped (`strip_html`) and descriptions capped at `2000` characters:

| Source Adapter | Endpoint / Mechanism | Notes |
| --- | --- | --- |
| `Remotive` | `https://remotive.com/api/remote-jobs` | Queries `software-dev`, `data`, `devops-sysadmin` (`limit=60`) |
| `Arbeitnow` | `https://www.arbeitnow.com/api/job-board-api` | Fetches `pages=2`; flags `visa_friendly` from `visa_sponsorship` / `visa` tag |
| `Jobicy` | `https://jobicy.com/api/v2/remote-jobs` | Queries `dev` and `data-science` (`count=50`) |
| `Himalayas` | `https://himalayas.app/jobs/api` | Fetches `limit=100, offset=0` |
| `RemoteOK` | `https://remoteok.com/api` | Public JSON feed, capped at `100` postings |
| `WeWorkRemotely` | 3 RSS XML feeds (`remote-programming`, `remote-back-end`, `remote-full-stack`) | Parses XML via `xml.etree.ElementTree`, splits `Company: Title` |
| `Greenhouse` | `https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true` | 9 company slugs in `profile.yaml`, fetched concurrently (`max_workers=6`) |
| `Lever` | `https://api.lever.co/v0/postings/{slug}?mode=json` | 2 company slugs (`palantir`, `spotify`), fetched concurrently |
| `Ashby` | `https://api.ashbyhq.com/posting-api/job-board/{slug}` | 5 company slugs (`openai`, `cohere`, `notion`, `linear`, `perplexity`), filters `isListed` |
| `Adzuna` | `https://api.adzuna.com/v1/api/jobs/{country}/search/1` | Optional (`in`, `us`, `gb`); skipped cleanly if `ADZUNA_APP_ID` / `ADZUNA_APP_KEY` unset |
| `TheMuse` | `https://www.themuse.com/api/public/jobs` | Adapter implemented (`Entry Level`, `Internship`, `Mid Level`); not currently in `sources.enabled` |

After all futures finish (failing sources log a warning and return `0` without crashing the pipeline), **in-run deduplication** merges jobs sharing the same `canonical_id`, keeping whichever copy has the longer `description`.

### Stage 2: Hard Filters & Deterministic Scoring (`src/matching/scorer.py`)
`score_job()` first rejects postings failing any hard filter:
1. **Age filter**: `job.age_days > profile.max_age_days` (`14` days).
2. **Title exclusions**: Substring match against `exclude_title_keywords` (e.g., `senior `, `staff `, `principal`, `director`, `lead `) or `exclude_non_tech_keywords`.
3. **High-experience regex**: `HIGH_EXPERIENCE_RE` (`\b(?:[5-9]|1[0-5])\+?\s*(?:years?|yrs?)\b`) in the title.
4. **Zero role relevance**: At least one keyword from `profile.target_roles` must match via token-boundary regex (`(?<![a-z0-9])<term>(?![a-z0-9])`), which handles special tokens like `c++`, `next.js`, `go`, and `ai` accurately.

Passing jobs are scored out of `100` (clamped `0..100`):
- **Role relevance (up to 45 pts):** `35 + min(10, (hits - 1) * 5)` for title matches, or `18 + min(8, (hits - 1) * 4)` for tag/description matches. Highest-scoring category becomes `ScoredJob.category`.
- **Skills match (up to 30 pts):** `min(30, len(matched_skills) * 4)` across all groups in `profile.skills` (stores top 8 matched skills).
- **Early-career fit (up to 15 pts, or -22 penalty):** `+15` if `junior_boost_keywords` appear in title/tags/job_type, `+8` if only in description; `-22` if `HIGH_EXPERIENCE_RE` (`5+ years`) appears in the description without early-career title signals.
- **Location / Remote / Visa (up to 15 pts):** `+15` for India keywords, else `+12` for `remote` / remote keywords, else `+10` for `visa_friendly` / US/EU/visa keywords.
- **Recency bonus (up to 5 pts):** `+5` (`<= 1d`), `+3` (`<= 3d`), `+1` (`<= 7d`).

Any job with `final_score < profile.min_match_score` (`35`) is dropped. `rank_jobs()` sorts survivors by `(score, -age_days)` descending.

### Stage 3: Deduplication & Persistent State (`src/storage/state.py`)
- **Job ID (`compute_job_id` in `src/models.py`)**:
  - Normalized `"{norm_company}|{norm_title}"` hashed with SHA-256 (`[:16]`) so identical roles posted across multiple boards share the same ID.
  - Falls back to `"{source}|{canonicalize_url(url)}"` (stripping `utm_*`, `ref`, `source`, `gh_src` query params) if company or title is missing.
- **State Lifecycle (`data/seen_jobs.json`)**:
  1. `SeenJobsStore.load()` reads `seen` and `runs` at startup.
  2. `store.prune(retention_days=45)` removes entries sent more than 45 days ago.
  3. `store.filter_unseen(ranked)` keeps only jobs not yet in `self.seen`, then slices `[:max_jobs_per_email]` (`25`).
  4. `store.mark_sent(selected)` is called **only after** `send_digest_email()` succeeds—if SMTP/Resend fails, jobs are not marked seen.
  5. `store.record_run(...)` appends telemetry (last `30` runs) and `store.save()` writes `data/seen_jobs.json` whenever `not dry_run`.

### Stage 4: Optional Gemini AI Summaries (`src/matching/llm_ranker.py`)
When `selected` is non-empty and `GEMINI_API_KEY` is set, `enrich_with_gemini()` sends the top `15` jobs to `gemini-2.5-flash:generateContent` requesting JSON (`[{"idx": ..., "summary": ...}]`, max 18 words per job). It **fails open**: any network/API/JSON error logs a warning and leaves the pipeline running with deterministic scores intact.

### Stage 5: Digest & Static Page Rendering (`src/notifier/renderer.py`)
- `render_email_subject()`: Formats `[Job Radar] <Mon DD>: <N> new matched jobs (<top 3 categories>)` in IST (`UTC+05:30`).
- `render_html_digest()`: Groups jobs by category, color-codes match badges (`>=80` green, `>=60` blue, else gray), escapes all dynamic HTML fields with `html.escape()`, and generates:
  - Email HTML (`standalone_page=False`)
  - Static archive HTML (`standalone_page=True`) written to `docs/index.html` on every run (falling back to `ranked[:max_items]` when `selected` is empty so the archive page stays populated).
- `render_plain_text()`: Plain-text multipart alternative for email clients.

### Stage 6: Email Delivery (`src/notifier/email_sender.py`)
`send_digest_email()` dispatches using available credentials:
1. **Primary — Gmail SMTP SSL (`send_via_smtp`)**:
   - Connects to `smtp.gmail.com:465` via `smtplib.SMTP_SSL` with `timeout=30`.
   - Strips spaces from `SMTP_APP_PASSWORD` (Google displays App Passwords as `xxxx xxxx xxxx xxxx`).
   - Sends multipart `alternative` (`text/plain` + `text/html`).
   - Catches both `SMTPAuthenticationError` and `SMTPServerDisconnected` during `server.login()` (Python's `smtplib` tries `AUTH PLAIN` then `AUTH LOGIN`; when Gmail rejects `AUTH PLAIN` with `535 5.7.8 BadCredentials`, it drops the socket on `AUTH LOGIN`, which otherwise surfaces as `SMTPServerDisconnected`) and raises a clear `RuntimeError` explaining the 16-character Google App Password requirement.
2. **Fallback — Resend API (`send_via_resend`)**:
   - If `SMTP_EMAIL` / `SMTP_APP_PASSWORD` are unset and `RESEND_API_KEY` is present, POSTs JSON to `https://api.resend.com/emails`.

---

## 5. GitHub Actions Workflows

### 1. `Automated Daily Job Search` (`.github/workflows/job-search.yml`)
- **Triggers**:
  - `schedule`: Cron expressions in **UTC** (currently configured with 3 test slots: `39 10 * * *`, `42 10 * * *`, `45 10 * * *` for 4:09 / 4:12 / 4:15 PM IST).
  - `workflow_dispatch`: Manual **"Run workflow"** button in the GitHub Actions UI.
- **Permissions & Concurrency**:
  - `permissions: contents: write` allows the job to push state commits back to `main`.
  - `concurrency: group: job-radar-daily, cancel-in-progress: false` queues overlapping runs rather than cancelling an in-progress run mid-commit.
- **Steps**:
  1. Checks out repo (`actions/checkout@v4`) and sets up Python `3.12` (`actions/setup-python@v5` with pip caching).
  2. Installs `requirements.txt` (`requests`, `PyYAML`, `beautifulsoup4`, `pytest`).
  3. Runs `python -m src.main` with GitHub Repository Secrets (`SMTP_EMAIL`, `SMTP_APP_PASSWORD`, `RECIPIENT_EMAIL`, and optional `RESEND_*`, `GEMINI_API_KEY`, `ADZUNA_*`).
  4. Stages `data/seen_jobs.json` and `docs/index.html`; if changed, commits as `github-actions[bot]` with `[skip ci]` (preventing an infinite CI trigger loop), runs `git pull --rebase`, and pushes to `main`.

> **Important GitHub `schedule` Limitations:**
> - GitHub enforces a **5-minute minimum interval** on `schedule` crons (1-minute intervals are not supported on GitHub Actions).
> - GitHub `schedule` triggers are **best-effort**, not exact-minute guaranteed—newly pushed schedules can take 15–30+ minutes to register and are often delayed under queue load. Use **Actions → Automated Daily Job Search → Run workflow** (`workflow_dispatch`) for instant verification.

### 2. `CI Tests` (`.github/workflows/ci.yml`)
- **Triggers**: Every `push` to `main` / `master` and every `pull_request`.
- **Steps**: Installs `requirements.txt` on Python `3.12` and runs `pytest -v`.

---

## 6. CLI Reference & Testing

### Running Locally
```powershell
# Run unit tests (use python -m pytest if pytest.exe is not on PATH)
.\.venv\Scripts\python.exe -m pytest -v

# Dry run: fetches live jobs, scores, updates docs/index.html, writes data/latest_preview.html
# Does NOT send email and does NOT modify data/seen_jobs.json
.\.venv\Scripts\python.exe -m src.main --dry-run

# Update docs/index.html and data/seen_jobs.json telemetry without sending email
.\.venv\Scripts\python.exe -m src.main --no-email

# Full live run (sends email + updates data/seen_jobs.json + updates docs/index.html)
.\.venv\Scripts\python.exe -m src.main

# Override max jobs per digest
.\.venv\Scripts\python.exe -m src.main --dry-run --limit 10
```

### Test Suite Coverage (`tests/`)
- `tests/test_models.py` — HTML stripping, URL canonicalization, cross-source `compute_job_id`, naive/UTC `age_days`
- `tests/test_scorer.py` — Early-career AI scoring, senior/staff & non-tech filtering, descending rank sort
- `tests/test_sources.py` — Arbeitnow visa/remote parsing, WeWorkRemotely RSS parsing, graceful Greenhouse/Lever board failure handling
- `tests/test_state.py` — `SeenJobsStore` JSON persistence, filtering, and 45-day pruning
- `tests/test_renderer.py` — HTML escaping and plain-text digest formatting
- `tests/test_email_sender.py` — App password space stripping and clear auth error handling on `SMTPServerDisconnected`

---

## 7. Operational Notes & Troubleshooting

- **`--dry-run` skips email by design:** It logs `Skipping email delivery (dry-run)` and writes `data/latest_preview.html` instead of calling `send_digest_email()`.
- **`.env` vs `.env.example`:** `src/config.py` loads `.env` (gitignored), never `.env.example` (tracked in Git). Always keep real credentials only in `.env` locally and in **GitHub Repository Secrets** for Actions.
- **Gmail `SMTPServerDisconnected` during login:** Caused by Gmail rejecting a regular password or invalid credentials on `AUTH PLAIN` and closing the socket on the `AUTH LOGIN` retry. Enable **2-Step Verification** on the sender Google account and use a **16-character Google App Password** for `SMTP_APP_PASSWORD`.
- **Keeping local & GitHub `data/seen_jobs.json` in sync:** If you run `python -m src.main` live locally, `data/seen_jobs.json` and `docs/index.html` are modified locally; run `git pull --rebase` (or use `--dry-run` locally) so local state doesn't conflict with commits pushed by `github-actions[bot]`.
