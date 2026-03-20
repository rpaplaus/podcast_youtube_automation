"""YouTube Data API v3 — update metadata, upload videos."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import Settings
from app.utils.logging import get_logger

log = get_logger(__name__)

# Scopes required for YouTube Data API
SCOPES = ["https://www.googleapis.com/auth/youtube", "https://www.googleapis.com/auth/youtube.upload"]
TOKEN_FILE = Path.home() / ".podcast_auto_youtube_token.json"


def authenticate_youtube():
    """Authenticate with YouTube OAuth2.

    Returns:
        Authorized YouTube API service object.
    """
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    creds = None

    # Load saved token
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)

    # Refresh or create new token
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            client_id = os.getenv("YOUTUBE_CLIENT_ID")
            client_secret = os.getenv("YOUTUBE_CLIENT_SECRET")

            if not client_id or not client_secret:
                raise ValueError(
                    "YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET must be set in .env"
                )

            client_config = {
                "installed": {
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                    "redirect_uris": ["http://localhost"],
                }
            }

            flow = InstalledAppFlow.from_client_config(client_config, SCOPES)
            creds = flow.run_local_server(port=0)

        # Save token for future use
        TOKEN_FILE.write_text(creds.to_json())
        log.info("youtube_token_saved", path=str(TOKEN_FILE))

    service = build("youtube", "v3", credentials=creds)
    log.info("youtube_authenticated")
    return service


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=30))
def update_video_metadata(
    video_id: str,
    title: str,
    description: str,
    tags: list[str] | None = None,
    category_id: str = "22",
) -> dict:
    """Update YouTube video metadata.

    Args:
        video_id: YouTube video ID.
        title: New video title.
        description: New video description.
        tags: List of tags.
        category_id: YouTube category ID.

    Returns:
        API response dict.
    """
    service = authenticate_youtube()

    body = {
        "id": video_id,
        "snippet": {
            "title": title,
            "description": description,
            "categoryId": category_id,
        },
    }

    if tags:
        body["snippet"]["tags"] = tags[:500]  # YouTube limit

    response = service.videos().update(
        part="snippet",
        body=body,
    ).execute()

    log.info("youtube_metadata_updated", video_id=video_id, title=title)
    return response


def format_youtube_description(
    summary_text: str,
    chapters: list[dict],
    links: list[str] | None = None,
) -> str:
    """Format a YouTube description with chapters.

    Args:
        summary_text: Description body text.
        chapters: List of chapter dicts with start_time and title.
        links: Optional list of links to include.

    Returns:
        Formatted YouTube description string.
    """
    lines = [summary_text, ""]

    # Chapters section
    if chapters:
        lines.append("⏱️ Chapters:")
        for ch in chapters:
            start = ch.get("start_time", "0:00")
            title = ch.get("title", "")
            lines.append(f"{start} {title}")
        lines.append("")

    # Links section
    if links:
        lines.append("🔗 Links:")
        for link in links:
            lines.append(f"• {link}")
        lines.append("")

    return "\n".join(lines)


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=30))
def upload_video(
    file_path: str | Path,
    title: str,
    description: str,
    tags: list[str] | None = None,
    category_id: str = "22",
    privacy_status: str = "private",
    schedule_time: str | None = None,
) -> dict:
    """Upload a video to YouTube.

    Args:
        file_path: Path to the video file.
        title: Video title.
        description: Video description.
        tags: List of tags.
        category_id: YouTube category ID.
        privacy_status: 'private', 'public', or 'unlisted'.
        schedule_time: ISO 8601 datetime for scheduled publishing.

    Returns:
        API response with video ID.
    """
    from googleapiclient.http import MediaFileUpload

    file_path = Path(file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"Video file not found: {file_path}")

    service = authenticate_youtube()

    body = {
        "snippet": {
            "title": title,
            "description": description,
            "categoryId": category_id,
        },
        "status": {
            "privacyStatus": privacy_status,
        },
    }

    if tags:
        body["snippet"]["tags"] = tags[:500]

    if schedule_time:
        body["status"]["privacyStatus"] = "private"
        body["status"]["publishAt"] = schedule_time

    media = MediaFileUpload(str(file_path), resumable=True)

    request = service.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media,
    )

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            log.info("youtube_upload_progress", progress=round(status.progress() * 100, 1))

    video_id = response["id"]
    log.info("youtube_video_uploaded", video_id=video_id, title=title)
    return response


def update_video_from_outputs(output_dir: Path, settings: Settings) -> Optional[dict]:
    """Update YouTube video using generated output files.

    Args:
        output_dir: Path to the output directory with generated files.
        settings: Application settings.

    Returns:
        API response or None.
    """
    youtube_file = output_dir / "youtube.json"
    chapters_file = output_dir / "chapters.json"
    media_info_file = output_dir / "media_info.json"

    if not youtube_file.exists():
        log.warning("youtube_json_not_found", dir=str(output_dir))
        return None

    seo = json.loads(youtube_file.read_text(encoding="utf-8"))
    chapters = []
    if chapters_file.exists():
        chapters = json.loads(chapters_file.read_text(encoding="utf-8"))

    media_info = {}
    if media_info_file.exists():
        media_info = json.loads(media_info_file.read_text(encoding="utf-8"))

    # Use first title option
    title = seo.get("titles", [""])[0] if seo.get("titles") else media_info.get("title", "")
    description = format_youtube_description(seo.get("description", ""), chapters)
    tags = seo.get("tags", [])

    # Get video ID from media info (YouTube source)
    source_url = media_info.get("source_url", "")
    video_id = _extract_video_id(source_url) if source_url else None

    if not video_id:
        log.warning("no_youtube_video_id", msg="Cannot update without video ID")
        # Save the prepared data for manual use
        prepared = {
            "title": title,
            "description": description,
            "tags": tags,
        }
        _save_json(output_dir / "youtube_prepared.json", prepared)
        return None

    return update_video_metadata(
        video_id=video_id,
        title=title,
        description=description,
        tags=tags,
        category_id=settings.publish.youtube_category,
    )


def _extract_video_id(url: str) -> Optional[str]:
    """Extract YouTube video ID from URL."""
    import re

    patterns = [
        r"(?:v=|/v/|youtu\.be/)([a-zA-Z0-9_-]{11})",
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    return None


def _save_json(path: Path, data) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
