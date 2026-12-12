# Automated Job Radar

Hands-free, cloud-scheduled job search pipeline that aggregates listings from **10+ public job boards & ATS feeds**, scores and filters them for **Entry-Level / Intern SDE, AI & Agentic AI Engineer, and Full-Stack / Backend** roles across **Remote, India, and US/Europe (Visa-friendly)**, deduplicates against past runs, and emails a responsive daily HTML digest at **9:00 AM IST** via **GitHub Actions**.

## Features

- **Zero-touch Cloud Automation**: Runs daily at `03:30 UTC` (`9:00 AM IST`) via [`.github/workflows/job-search.yml`](.github/workflows/job-search.yml) — works even when your computer is off.
- **Multi-Source Aggregation**:
  - **Remote & Global Tech Boards**: Remotive, Arbeitnow (EU/US/Visa/Remote), Jobicy, Himalayas, RemoteOK, WeWorkRemotely
  - **Direct Company ATS Feeds**: Greenhouse, Lever & Ashby public boards (OpenAI, Anthropic, Perplexity, Cohere, Notion, Linear, Vercel, Scale AI, Cloudflare, Stripe, Figma, Coinbase, Palantir, Spotify, etc.)
  - **Optional Expansion**: Adzuna API (`ADZUNA_APP_ID` / `ADZUNA_APP_KEY`) for expanded India/US/UK search
- **Smart Scoring & Filtering**:
  - Boosts early-career / intern / new-grad roles and filters out senior/staff/director/non-tech noise.
  - Token-boundary skill matching across Python, TypeScript, AI/Agentic AI (LLM, RAG, LangGraph, MCP), FastAPI, React, Docker, SQL, etc.
  - Optional Gemini API (`GEMINI_API_KEY`) 1-sentence fit summaries.
- **Deduplication & Archive**:
  - Tracks sent jobs in `data/seen_jobs.json` (auto-committed by GitHub Actions and pruned after 45 days).
  - Generates a static HTML view at `docs/index.html` (ready for GitHub Pages).

## GitHub Actions Secrets Setup

In your GitHub repository → **Settings → Secrets and variables → Actions**, add:

| Secret | Required? | Description |
| --- | --- | --- |
| `SMTP_EMAIL` | Yes (for Gmail) | Your Gmail address (e.g., `sayansamantabirth2005@gmail.com`) |
| `SMTP_APP_PASSWORD` | Yes (for Gmail) | 16-character [Google App Password](https://myaccount.google.com/apppasswords) |
| `RECIPIENT_EMAIL` | Optional | Defaults to `candidate.email` in `config/profile.yaml` or `SMTP_EMAIL` |
| `RESEND_API_KEY` | Optional | Alternative to Gmail SMTP if using Resend |
| `GEMINI_API_KEY` | Optional | Adds AI-generated 1-line role fit notes |
| `ADZUNA_APP_ID` / `ADZUNA_APP_KEY` | Optional | Adds Adzuna India/US/UK search results |

## Local Usage & Testing

```bash
pip install -r requirements.txt
pytest -v

# Dry run (fetches live jobs, scores them, writes preview HTML without emailing or modifying seen_jobs.json)
python -m src.main --dry-run
```

## Customization

Edit `config/profile.yaml` to adjust target role keywords, skills, locations, company ATS boards, minimum score threshold, or schedule preferences.
