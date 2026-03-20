"""Media downloader — YouTube, local files, and future sources."""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import INPUT_DIR
from app.utils.files import generate_slug, safe_filename
from app.utils.logging import get_logger

log = get_logger(__name__)


@dataclass
class MediaInfo:
    """Metadata about a downloaded/imported media file."""

    file_path: Path
    slug: str
    title: str
    source_url: Optional[str] = None
    description: Optional[str] = None
    upload_date: Optional[str] = None
    duration: Optional[float] = None
    original_filename: str = ""
    metadata: dict = field(default_factory=dict)


def detect_source(input_str: str) -> str:
    """Detect the type of media source.

    Args:
        input_str: URL or file path string.

    Returns:
        Source type: 'youtube', 'local', 'gdrive', 'dropbox', or 'unknown'.
    """
    input_str = input_str.strip()

    # YouTube patterns
    youtube_patterns = [
        r"(https?://)?(www\.)?(youtube\.com|youtu\.be)/",
        r"(https?://)?(www\.)?youtube\.com/watch\?v=",
        r"(https?://)?youtu\.be/",
    ]
    for pattern in youtube_patterns:
        if re.match(pattern, input_str):
            return "youtube"

    # Google Drive
    if "drive.google.com" in input_str:
        return "gdrive"

    # Dropbox
    if "dropbox.com" in input_str:
        return "dropbox"

    # Local file
    path = Path(input_str)
    if path.exists() and path.is_file():
        return "local"

    # Local directory
    if path.exists() and path.is_dir():
        return "local_dir"

    return "unknown"


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=30))
def download_youtube(url: str, output_dir: Path | None = None) -> MediaInfo:
    """Download a YouTube video and extract metadata.

    Args:
        url: YouTube video URL.
        output_dir: Directory to save the downloaded file. Defaults to input/.

    Returns:
        MediaInfo with file path and metadata.
    """
    import yt_dlp

    if output_dir is None:
        output_dir = INPUT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)

    log.info("downloading_youtube", url=url, output_dir=str(output_dir))

    ydl_opts = {
        "format": "bestaudio[ext=m4a]/bestaudio/best",
        "outtmpl": str(output_dir / "%(title)s.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "extract_flat": False,
        "writeinfojson": False,
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        filename = ydl.prepare_filename(info)

    file_path = Path(filename)
    if not file_path.exists():
        # Try finding the actual downloaded file (extension may differ)
        for ext in [".m4a", ".webm", ".mp4", ".opus", ".mp3"]:
            candidate = file_path.with_suffix(ext)
            if candidate.exists():
                file_path = candidate
                break

    title = info.get("title", "untitled")
    upload_date = info.get("upload_date", "")
    date = None
    if upload_date:
        try:
            date = datetime.strptime(upload_date, "%Y%m%d")
        except ValueError:
            pass

    slug = generate_slug(title, date)

    media_info = MediaInfo(
        file_path=file_path,
        slug=slug,
        title=title,
        source_url=url,
        description=info.get("description", ""),
        upload_date=upload_date,
        duration=info.get("duration"),
        original_filename=file_path.name,
        metadata={
            "channel": info.get("channel", ""),
            "channel_id": info.get("channel_id", ""),
            "view_count": info.get("view_count"),
            "like_count": info.get("like_count"),
            "categories": info.get("categories", []),
            "tags": info.get("tags", []),
        },
    )

    log.info(
        "youtube_download_complete",
        title=title,
        slug=slug,
        duration=info.get("duration"),
        file=str(file_path),
    )

    return media_info


def copy_local(file_path: str | Path, output_dir: Path | None = None) -> MediaInfo:
    """Import a local media file.

    Args:
        file_path: Path to the local file.
        output_dir: Working directory. Defaults to input/.

    Returns:
        MediaInfo with file path and metadata.
    """
    source = Path(file_path).resolve()
    if not source.exists():
        raise FileNotFoundError(f"File not found: {source}")

    if output_dir is None:
        output_dir = INPUT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)

    title = source.stem
    slug = generate_slug(title)

    # Copy to working directory
    dest = output_dir / source.name
    if dest != source:
        shutil.copy2(source, dest)
        log.info("local_file_copied", source=str(source), dest=str(dest))
    else:
        log.info("local_file_in_place", path=str(source))

    return MediaInfo(
        file_path=dest,
        slug=slug,
        title=title,
        original_filename=source.name,
    )


def ingest(input_str: str, output_dir: Path | None = None) -> MediaInfo:
    """Main ingest dispatcher — detect source and download/import.

    Args:
        input_str: URL or file path.
        output_dir: Working directory for downloads.

    Returns:
        MediaInfo with file path and metadata.

    Raises:
        ValueError: If the source type is unsupported.
    """
    source_type = detect_source(input_str)
    log.info("ingest_start", input=input_str, source_type=source_type)

    if source_type == "youtube":
        return download_youtube(input_str, output_dir)
    elif source_type == "local":
        return copy_local(input_str, output_dir)
    elif source_type == "gdrive":
        raise NotImplementedError("Google Drive download not yet implemented")
    elif source_type == "dropbox":
        raise NotImplementedError("Dropbox download not yet implemented")
    else:
        # Try as local file path anyway
        path = Path(input_str)
        if path.exists():
            return copy_local(input_str, output_dir)
        raise ValueError(f"Unsupported or unrecognized source: {input_str}")
