"""Notification module — Slack webhook and Gmail email notifications."""

from __future__ import annotations

import json
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

from tenacity import retry, stop_after_attempt, wait_exponential

from app.utils.logging import get_logger

log = get_logger(__name__)


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=30))
def send_slack(webhook_url: str, message: str) -> None:
    """Send a message via Slack webhook.

    Args:
        webhook_url: Slack incoming webhook URL.
        message: Message text (supports Slack markdown).
    """
    import requests

    payload = {"text": message}
    response = requests.post(webhook_url, json=payload, timeout=10)
    response.raise_for_status()

    log.info("slack_message_sent", chars=len(message))


def send_email(
    to: str,
    subject: str,
    body: str,
    html_body: str | None = None,
) -> None:
    """Send an email via Gmail SMTP.

    Args:
        to: Recipient email address.
        subject: Email subject.
        body: Plain text body.
        html_body: Optional HTML body (sent as alternative).
    """
    gmail_user = os.getenv("GMAIL_USER")
    gmail_password = os.getenv("GMAIL_PASSWORD")

    if not gmail_user or not gmail_password:
        raise ValueError("GMAIL_USER and GMAIL_PASSWORD must be set in .env")

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = gmail_user
    msg["To"] = to

    msg.attach(MIMEText(body, "plain"))
    if html_body:
        msg.attach(MIMEText(html_body, "html"))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(gmail_user, gmail_password)
        server.sendmail(gmail_user, to, msg.as_string())

    log.info("email_sent", to=to, subject=subject)


def _format_notification_message(output_dir: Path, report: dict) -> str:
    """Format a notification message with pipeline results.

    Args:
        output_dir: Path to the output directory.
        report: Pipeline execution report.

    Returns:
        Formatted notification message.
    """
    title = report.get("title", "Untitled")
    status = report.get("status", "unknown")
    elapsed = report.get("elapsed_human", report.get("elapsed_seconds", "?"))
    steps = ", ".join(report.get("steps_run", []))
    errors = report.get("errors", [])

    status_emoji = "✅" if status == "completed" else "❌"

    lines = [
        f"{status_emoji} *Podcast/YouTube Automation*",
        f"*Title:* {title}",
        f"*Status:* {status}",
        f"*Time:* {elapsed}",
        f"*Steps:* {steps}",
    ]

    if report.get("slug"):
        lines.append(f"*Output:* outputs/{report['slug']}/")

    if report.get("duration_seconds"):
        duration_min = round(report["duration_seconds"] / 60, 1)
        lines.append(f"*Duration:* {duration_min} min")

    if report.get("transcript_segments"):
        lines.append(f"*Segments:* {report['transcript_segments']}")

    if errors:
        lines.append("")
        lines.append("*Errors:*")
        for err in errors:
            lines.append(f"  ⚠️ {err}")

    return "\n".join(lines)


def send_slack_notification(output_dir: Path, report: dict) -> None:
    """Send a Slack notification with pipeline results.

    Args:
        output_dir: Path to outputs.
        report: Pipeline report dict.
    """
    webhook_url = os.getenv("SLACK_WEBHOOK_URL")
    if not webhook_url:
        log.warning("slack_webhook_not_set")
        return

    message = _format_notification_message(output_dir, report)
    send_slack(webhook_url, message)


def send_email_notification(output_dir: Path, report: dict) -> None:
    """Send an email notification with pipeline results.

    Args:
        output_dir: Path to outputs.
        report: Pipeline report dict.
    """
    email_to = os.getenv("EMAIL_TO")
    if not email_to:
        log.warning("email_to_not_set")
        return

    title = report.get("title", "Untitled")
    status = report.get("status", "unknown")
    subject = f"[Podcast Auto] {status.upper()}: {title}"

    body = _format_notification_message(output_dir, report)
    send_email(email_to, subject, body)
