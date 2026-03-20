"""WordPress REST API — create posts, upload media."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

import requests
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import Settings
from app.utils.logging import get_logger

log = get_logger(__name__)


def _get_auth() -> tuple[str, str]:
    """Get WordPress auth credentials from environment."""
    user = os.getenv("WORDPRESS_USER", "")
    password = os.getenv("WORDPRESS_APP_PASSWORD", "")
    if not user or not password:
        raise ValueError("WORDPRESS_USER and WORDPRESS_APP_PASSWORD must be set in .env")
    return (user, password)


def _get_base_url() -> str:
    """Get WordPress REST API base URL."""
    url = os.getenv("WORDPRESS_URL", "").rstrip("/")
    if not url:
        raise ValueError("WORDPRESS_URL must be set in .env")
    return f"{url}/wp-json/wp/v2"


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=30))
def create_post(
    title: str,
    content: str,
    status: str = "draft",
    categories: list[int] | None = None,
    tags: list[int] | None = None,
    slug: str | None = None,
) -> dict:
    """Create a WordPress post.

    Args:
        title: Post title.
        content: HTML content body.
        status: 'draft', 'publish', or 'pending'.
        categories: List of category IDs.
        tags: List of tag IDs.
        slug: URL slug (for idempotency check).

    Returns:
        API response dict with post data.
    """
    base_url = _get_base_url()
    auth = _get_auth()

    # Idempotency: check if post with this slug already exists
    if slug:
        existing = _find_post_by_slug(slug)
        if existing:
            log.info("wordpress_post_exists", slug=slug, id=existing["id"])
            return existing

    data = {
        "title": title,
        "content": content,
        "status": status,
    }

    if slug:
        data["slug"] = slug

    if categories:
        data["categories"] = categories

    if tags:
        data["tags"] = tags

    response = requests.post(
        f"{base_url}/posts",
        auth=auth,
        json=data,
        timeout=30,
    )
    response.raise_for_status()
    result = response.json()

    log.info("wordpress_post_created", id=result["id"], slug=result.get("slug"), status=status)
    return result


def _find_post_by_slug(slug: str) -> Optional[dict]:
    """Find an existing post by slug."""
    try:
        base_url = _get_base_url()
        auth = _get_auth()

        response = requests.get(
            f"{base_url}/posts",
            auth=auth,
            params={"slug": slug, "status": "any"},
            timeout=15,
        )
        response.raise_for_status()
        posts = response.json()

        return posts[0] if posts else None
    except Exception:
        return None


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=30))
def upload_media(image_path: str | Path, title: str = "") -> dict:
    """Upload a media file (image) to WordPress.

    Args:
        image_path: Path to the image file.
        title: Media title.

    Returns:
        API response with media ID and URL.
    """
    image_path = Path(image_path)
    if not image_path.exists():
        raise FileNotFoundError(f"Image not found: {image_path}")

    base_url = _get_base_url()
    auth = _get_auth()

    mime_types = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".gif": "image/gif",
        ".webp": "image/webp",
    }
    content_type = mime_types.get(image_path.suffix.lower(), "application/octet-stream")

    headers = {
        "Content-Type": content_type,
        "Content-Disposition": f'attachment; filename="{image_path.name}"',
    }

    with open(image_path, "rb") as f:
        response = requests.post(
            f"{base_url}/media",
            auth=auth,
            headers=headers,
            data=f,
            timeout=60,
        )

    response.raise_for_status()
    result = response.json()

    log.info("wordpress_media_uploaded", id=result["id"], url=result.get("source_url"))
    return result


def _markdown_to_html(markdown_text: str) -> str:
    """Convert Markdown to HTML for WordPress.

    Simple conversion that handles basic Markdown syntax.
    For production, consider using a library like markdown2.
    """
    import re

    html = markdown_text

    # Headers
    html = re.sub(r"^### (.+)$", r"<h3>\1</h3>", html, flags=re.MULTILINE)
    html = re.sub(r"^## (.+)$", r"<h2>\1</h2>", html, flags=re.MULTILINE)
    html = re.sub(r"^# (.+)$", r"<h1>\1</h1>", html, flags=re.MULTILINE)

    # Bold and italic
    html = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html)
    html = re.sub(r"\*(.+?)\*", r"<em>\1</em>", html)

    # Blockquotes
    html = re.sub(r"^> (.+)$", r"<blockquote>\1</blockquote>", html, flags=re.MULTILINE)

    # Lists
    html = re.sub(r"^- (.+)$", r"<li>\1</li>", html, flags=re.MULTILINE)
    html = re.sub(r"(<li>.+</li>\n?)+", lambda m: f"<ul>\n{m.group()}</ul>\n", html)

    # Links
    html = re.sub(r"\[(.+?)\]\((.+?)\)", r'<a href="\2">\1</a>', html)

    # Paragraphs (basic)
    paragraphs = html.split("\n\n")
    result = []
    for p in paragraphs:
        p = p.strip()
        if p and not p.startswith("<"):
            result.append(f"<p>{p}</p>")
        elif p:
            result.append(p)
    html = "\n\n".join(result)

    return html


def create_post_from_outputs(output_dir: Path, settings: Settings) -> Optional[dict]:
    """Create a WordPress post using generated output files.

    Args:
        output_dir: Path to the output directory with generated files.
        settings: Application settings.

    Returns:
        API response or None.
    """
    blog_file = output_dir / "blog.md"
    media_info_file = output_dir / "media_info.json"
    seo_file = output_dir / "youtube.json"
    publish_file = output_dir / "publish_wordpress.json"

    # Idempotency check
    if publish_file.exists():
        log.info("wordpress_post_already_created", skipped=True, file=str(publish_file))
        return json.loads(publish_file.read_text(encoding="utf-8"))

    if not blog_file.exists():
        log.warning("blog_md_not_found", dir=str(output_dir))
        return None

    blog_md = blog_file.read_text(encoding="utf-8")
    blog_html = _markdown_to_html(blog_md)

    # Get title
    title = "Untitled"
    if seo_file.exists():
        seo = json.loads(seo_file.read_text(encoding="utf-8"))
        titles = seo.get("titles", [])
        if titles:
            title = titles[0]
    elif media_info_file.exists():
        info = json.loads(media_info_file.read_text(encoding="utf-8"))
        title = info.get("title", title)

    slug = output_dir.name

    response = create_post(
        title=title,
        content=blog_html,
        status=settings.publish.wordpress_status,
        slug=slug,
    )

    if response:
        with open(publish_file, "w", encoding="utf-8") as f:
            json.dump(response, f, ensure_ascii=False, indent=2)

    return response
