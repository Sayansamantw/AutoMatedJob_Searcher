"""Responsive HTML email, plain-text digest, and static archive renderer."""

from __future__ import annotations

import html
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from src.models import ScoredJob

IST = timezone(timedelta(hours=5, minutes=30))


def _format_age(age_days: int | None) -> str:
    if age_days is None:
        return "Recent"
    if age_days == 0:
        return "Today"
    if age_days == 1:
        return "1d ago"
    return f"{age_days}d ago"


def _score_color(score: int) -> str:
    if score >= 80:
        return "#059669"
    if score >= 60:
        return "#2563eb"
    return "#6b7280"


def render_email_subject(prefix: str, jobs: list[ScoredJob]) -> str:
    """Build a concise, informative email subject line."""
    today_ist = datetime.now(IST).strftime("%b %d")
    if not jobs:
        return f"{prefix} {today_ist}: No new high-match roles today"
    top_roles = ", ".join(dict.fromkeys(j.category for j in jobs[:3]))
    return f"{prefix} {today_ist}: {len(jobs)} new matched jobs ({top_roles})"


def render_plain_text(
    candidate_name: str,
    jobs: list[ScoredJob],
    total_fetched: int,
    source_counts: dict[str, int],
) -> str:
    """Render clean plain-text email fallback."""
    today_str = datetime.now(IST).strftime("%A, %d %b %Y · %I:%M %p IST")
    lines = [
        f"Hi {candidate_name},",
        "",
        f"Automated Job Radar Digest — {today_str}",
        f"Scanned {total_fetched} listings across {len(source_counts)} sources; found {len(jobs)} new matches.",
        "",
    ]
    if not jobs:
        lines.append("No brand-new high-relevance jobs appeared since your last digest.")
        return "\n".join(lines)

    for idx, sj in enumerate(jobs, start=1):
        j = sj.job
        skills_str = ", ".join(sj.matched_skills) if sj.matched_skills else "General fit"
        lines.extend(
            [
                f"{idx}. [{sj.score}%] {j.title} — {j.company}",
                f"   Category: {sj.category} | Location: {j.location} | Posted: {_format_age(j.age_days)} | Source: {j.source}",
                f"   Skills: {skills_str}",
                *([f"   AI Fit: {sj.ai_summary}"] if sj.ai_summary else []),
                f"   Apply: {j.url}",
                "",
            ]
        )
    return "\n".join(lines)


def render_html_digest(
    candidate_name: str,
    jobs: list[ScoredJob],
    total_fetched: int,
    source_counts: dict[str, int],
    standalone_page: bool = False,
) -> str:
    """Render a clean, mobile-friendly HTML digest for email and GitHub Pages."""
    today_str = datetime.now(IST).strftime("%a, %d %b %Y · %I:%M %p IST")
    grouped: dict[str, list[ScoredJob]] = defaultdict(list)
    for sj in jobs:
        grouped[sj.category].append(sj)

    active_sources = sum(1 for count in source_counts.values() if count > 0)
    source_summary = ", ".join(
        f"{name} ({count})" for name, count in sorted(source_counts.items()) if count > 0
    )

    sections_html: list[str] = []
    if not jobs:
        sections_html.append(
            """
            <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:12px;padding:24px;text-align:center;color:#475569;">
              <p style="margin:0;font-size:16px;font-weight:600;color:#0f172a;">All caught up for today!</p>
              <p style="margin:8px 0 0;font-size:14px;">The pipeline scanned all sources and found no brand-new roles above your match threshold since the last email.</p>
            </div>
            """
        )
    else:
        for category, items in grouped.items():
            cards: list[str] = []
            for sj in items:
                j = sj.job
                badge_color = _score_color(sj.score)
                skills_pills = "".join(
                    f'<span style="display:inline-block;background:#eff6ff;color:#1d4ed8;border:1px solid #dbeafe;border-radius:999px;padding:2px 8px;font-size:11px;margin:2px 4px 2px 0;">{html.escape(skill)}</span>'
                    for skill in sj.matched_skills[:6]
                )
                salary_html = (
                    f'<span style="color:#059669;font-weight:600;"> · {html.escape(j.salary)}</span>'
                    if j.salary
                    else ""
                )
                visa_html = (
                    '<span style="display:inline-block;background:#ecfdf5;color:#047857;border-radius:6px;padding:2px 6px;font-size:11px;font-weight:600;margin-left:6px;">Visa Friendly</span>'
                    if j.visa_friendly
                    else ""
                )
                ai_note = (
                    f'<p style="margin:8px 0 0;font-size:13px;color:#334155;background:#f8fafc;padding:8px 10px;border-left:3px solid #6366f1;border-radius:4px;">{html.escape(sj.ai_summary)}</p>'
                    if sj.ai_summary
                    else ""
                )
                cards.append(
                    f"""
                    <div style="border:1px solid #e2e8f0;border-radius:12px;padding:16px;margin-bottom:12px;background:#ffffff;">
                      <table width="100%" cellpadding="0" cellspacing="0" border="0">
                        <tr>
                          <td style="vertical-align:top;">
                            <div style="font-size:16px;font-weight:700;color:#0f172a;line-height:1.35;">
                              {html.escape(j.title)}
                            </div>
                            <div style="font-size:14px;color:#334155;margin-top:4px;">
                              <strong>{html.escape(j.company)}</strong> · {html.escape(j.location)}{salary_html}{visa_html}
                            </div>
                            <div style="font-size:12px;color:#64748b;margin-top:4px;">
                              Source: {html.escape(j.source)} · Posted: {_format_age(j.age_days)}
                            </div>
                          </td>
                          <td style="vertical-align:top;text-align:right;white-space:nowrap;padding-left:12px;">
                            <span style="display:inline-block;background:{badge_color};color:#ffffff;font-size:12px;font-weight:700;border-radius:999px;padding:4px 10px;">
                              {sj.score}% Match
                            </span>
                          </td>
                        </tr>
                      </table>
                      {f'<div style="margin-top:10px;">{skills_pills}</div>' if skills_pills else ''}
                      {ai_note}
                      <div style="margin-top:12px;">
                        <a href="{html.escape(j.url)}" target="_blank" rel="noopener noreferrer"
                           style="display:inline-block;background:#0f172a;color:#ffffff;text-decoration:none;font-size:13px;font-weight:600;padding:8px 14px;border-radius:8px;">
                          Apply Now &rarr;
                        </a>
                      </div>
                    </div>
                    """
                )
            sections_html.append(
                f"""
                <div style="margin-top:22px;">
                  <h2 style="font-size:15px;text-transform:uppercase;letter-spacing:0.05em;color:#475569;margin:0 0 10px;border-bottom:2px solid #e2e8f0;padding-bottom:6px;">
                    {html.escape(category)} ({len(items)})
                  </h2>
                  {"".join(cards)}
                </div>
                """
            )

    page_title = f"Job Radar Digest — {today_str}"
    footer_note = (
        "Live static dashboard generated automatically by GitHub Actions."
        if standalone_page
        else "Sent automatically by your GitHub Actions Job Radar pipeline. Zero manual triggers required."
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(page_title)}</title>
</head>
<body style="margin:0;padding:0;background:#f1f5f9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#0f172a;">
  <div style="max-width:680px;margin:24px auto;background:#ffffff;border-radius:16px;overflow:hidden;border:1px solid #e2e8f0;">
    <div style="background:linear-gradient(135deg,#0f172a 0%,#1e293b 100%);color:#ffffff;padding:24px 28px;">
      <div style="font-size:12px;text-transform:uppercase;letter-spacing:0.08em;color:#94a3b8;font-weight:600;">
        Automated Job Radar
      </div>
      <h1 style="margin:6px 0 4px;font-size:22px;font-weight:700;">
        Hi {html.escape(candidate_name)}, here are your matched jobs
      </h1>
      <div style="font-size:13px;color:#cbd5e1;">
        {html.escape(today_str)}
      </div>
    </div>

    <div style="padding:20px 28px 28px;">
      <table width="100%" cellpadding="0" cellspacing="0" border="0" style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:12px 16px;">
        <tr>
          <td style="font-size:13px;color:#334155;">
            <strong style="color:#0f172a;">{len(jobs)}</strong> new matches ·
            <strong style="color:#0f172a;">{total_fetched}</strong> scanned ·
            <strong style="color:#0f172a;">{active_sources}</strong> active boards
          </td>
        </tr>
      </table>

      {"".join(sections_html)}

      <div style="margin-top:26px;padding-top:16px;border-top:1px solid #e2e8f0;font-size:12px;color:#64748b;line-height:1.5;">
        <div><strong>Sources checked:</strong> {html.escape(source_summary or 'None')}</div>
        <div style="margin-top:6px;">{html.escape(footer_note)}</div>
      </div>
    </div>
  </div>
</body>
</html>
"""
