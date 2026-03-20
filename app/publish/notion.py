"""Notion API — create pages with structured content."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import Settings
from app.utils.logging import get_logger

log = get_logger(__name__)


def _get_client():
    """Get Notion client."""
    from notion_client import Client

    token = os.getenv("NOTION_TOKEN")
    if not token:
        raise ValueError("NOTION_TOKEN must be set in .env")
    return Client(auth=token)


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=30))
def create_page(
    database_id: str,
    title: str,
    summary: str = "",
    transcript: str = "",
    links: list[str] | None = None,
    tags: list[str] | None = None,
) -> dict:
    """Create a Notion page in a database.

    Args:
        database_id: Notion database ID.
        title: Page title.
        summary: Content summary.
        transcript: Full transcript text.
        links: List of related links.
        tags: List of tags (multi-select).

    Returns:
        API response dict.
    """
    notion = _get_client()

    # Build properties
    properties = {
        "Name": {"title": [{"text": {"content": title}}]},
    }

    if tags:
        properties["Tags"] = {"multi_select": [{"name": tag} for tag in tags[:10]]}

    # Build page content blocks
    children = []

    # Summary section
    if summary:
        children.append(_heading_block("📝 Summary", level=2))
        children.extend(_text_to_blocks(summary))
        children.append(_divider_block())

    # Links section
    if links:
        children.append(_heading_block("🔗 Links", level=2))
        for link in links:
            children.append(_text_block(f"• {link}"))
        children.append(_divider_block())

    # Transcript section (as toggle)
    if transcript:
        children.append(_heading_block("🎙️ Transcript", level=2))
        # Split transcript into chunks (Notion block text limit is 2000 chars)
        chunks = _chunk_text(transcript, max_chars=1900)
        for chunk in chunks:
            children.append(_text_block(chunk))

    # Notion API limit: max 100 blocks per request
    if len(children) > 100:
        children = children[:100]
        log.warning("notion_blocks_truncated", original=len(children))

    response = notion.pages.create(
        parent={"database_id": database_id},
        properties=properties,
        children=children,
    )

    log.info("notion_page_created", id=response["id"], title=title)
    return response


def _heading_block(text: str, level: int = 2) -> dict:
    """Create a heading block."""
    key = f"heading_{level}"
    return {
        "object": "block",
        "type": key,
        key: {
            "rich_text": [{"type": "text", "text": {"content": text}}],
        },
    }


def _text_block(text: str) -> dict:
    """Create a paragraph block."""
    return {
        "object": "block",
        "type": "paragraph",
        "paragraph": {
            "rich_text": [{"type": "text", "text": {"content": text[:2000]}}],
        },
    }


def _divider_block() -> dict:
    """Create a divider block."""
    return {"object": "block", "type": "divider", "divider": {}}


def _callout_block(text: str, emoji: str = "💡") -> dict:
    """Create a callout block."""
    return {
        "object": "block",
        "type": "callout",
        "callout": {
            "rich_text": [{"type": "text", "text": {"content": text[:2000]}}],
            "icon": {"type": "emoji", "emoji": emoji},
        },
    }


def _text_to_blocks(text: str) -> list[dict]:
    """Convert multi-line text to paragraph blocks."""
    blocks = []
    for paragraph in text.split("\n\n"):
        paragraph = paragraph.strip()
        if paragraph:
            blocks.append(_text_block(paragraph))
    return blocks or [_text_block(text)]


def _chunk_text(text: str, max_chars: int = 1900) -> list[str]:
    """Split text into chunks respecting word boundaries."""
    chunks = []
    while text:
        if len(text) <= max_chars:
            chunks.append(text)
            break
        # Find last space before limit
        split_pos = text.rfind(" ", 0, max_chars)
        if split_pos == -1:
            split_pos = max_chars
        chunks.append(text[:split_pos])
        text = text[split_pos:].strip()
    return chunks


def create_page_from_outputs(output_dir: Path, settings: Settings) -> Optional[dict]:
    """Create a Notion page using generated output files.

    Args:
        output_dir: Path to the output directory.
        settings: Application settings.

    Returns:
        API response or None.
    """
    database_id = os.getenv("NOTION_DATABASE_ID")
    if not database_id:
        log.warning("notion_database_id_not_set")
        return None

    media_info_file = output_dir / "media_info.json"
    summary_file = output_dir / "summary.json"
    transcript_file = output_dir / "transcript.json"
    seo_file = output_dir / "youtube.json"
    publish_file = output_dir / "publish_notion.json"

    # Idempotency check
    if publish_file.exists():
        log.info("notion_page_already_created", skipped=True, file=str(publish_file))
        return json.loads(publish_file.read_text(encoding="utf-8"))

    title = "Untitled"
    if media_info_file.exists():
        info = json.loads(media_info_file.read_text(encoding="utf-8"))
        title = info.get("title", title)

    summary_text = ""
    if summary_file.exists():
        summary_data = json.loads(summary_file.read_text(encoding="utf-8"))
        tldr = summary_data.get("tldr", "")
        key_points = summary_data.get("key_points", [])
        summary_text = tldr + "\n\n" + "\n".join(f"• {p}" for p in key_points)

    transcript_text = ""
    if transcript_file.exists():
        segments = json.loads(transcript_file.read_text(encoding="utf-8"))
        transcript_text = " ".join(seg.get("text", "") for seg in segments)

    tags = []
    if seo_file.exists():
        seo = json.loads(seo_file.read_text(encoding="utf-8"))
        tags = seo.get("tags", [])[:10]

    links = []
    if media_info_file.exists():
        info = json.loads(media_info_file.read_text(encoding="utf-8"))
        if info.get("source_url"):
            links.append(info["source_url"])

    response = create_page(
        database_id=database_id,
        title=title,
        summary=summary_text,
        transcript=transcript_text,
        links=links,
        tags=tags,
    )

    if response:
        with open(publish_file, "w", encoding="utf-8") as f:
            json.dump(response, f, ensure_ascii=False, indent=2)

    return response
