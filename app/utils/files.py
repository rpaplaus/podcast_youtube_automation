"""File and path utilities."""

from __future__ import annotations

import re
import shutil
from datetime import datetime
from pathlib import Path

from app.config import OUTPUTS_DIR


def generate_slug(title: str, date: datetime | None = None) -> str:
    """Generate a URL-safe slug from title and date.

    Args:
        title: Content title.
        date: Date for the slug prefix. Defaults to today.

    Returns:
        Slug string like '2026-03-19-titulo-curto'.
    """
    if date is None:
        date = datetime.now()

    date_str = date.strftime("%Y-%m-%d")

    # Normalize: lowercase, replace spaces/special chars with hyphens
    slug = title.lower().strip()
    slug = re.sub(r"[àáâãä]", "a", slug)
    slug = re.sub(r"[èéêë]", "e", slug)
    slug = re.sub(r"[ìíîï]", "i", slug)
    slug = re.sub(r"[òóôõö]", "o", slug)
    slug = re.sub(r"[ùúûü]", "u", slug)
    slug = re.sub(r"[ç]", "c", slug)
    slug = re.sub(r"[^a-z0-9\s-]", "", slug)
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = re.sub(r"-+", "-", slug)
    slug = slug.strip("-")

    # Truncate to keep it short
    words = slug.split("-")[:6]
    slug = "-".join(words)

    return f"{date_str}-{slug}"


def ensure_output_dir(slug: str) -> Path:
    """Create the output directory for a given slug.

    Args:
        slug: The content slug.

    Returns:
        Path to the output directory.
    """
    output_dir = OUTPUTS_DIR / slug
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir


def copy_to_working_dir(source: str | Path, target_dir: str | Path) -> Path:
    """Copy a file to the working directory.

    Args:
        source: Source file path.
        target_dir: Target directory.

    Returns:
        Path to the copied file.
    """
    source = Path(source)
    target_dir = Path(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    dest = target_dir / source.name
    shutil.copy2(source, dest)
    return dest


def safe_filename(name: str) -> str:
    """Sanitize a string for use as a filename.

    Args:
        name: Original filename.

    Returns:
        Sanitized filename string.
    """
    name = re.sub(r'[<>:"/\\|?*]', "", name)
    name = name.strip(". ")
    return name or "untitled"
