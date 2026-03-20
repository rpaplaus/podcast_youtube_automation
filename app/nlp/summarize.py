"""LLM-powered content generation — summaries, chapters, SEO, blog posts."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Optional

from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import Settings, get_settings
from app.nlp.prompts import (
    BLOG_PROMPT,
    CHAPTERS_PROMPT,
    SEO_PROMPT,
    SOCIAL_PROMPT,
    SUMMARIZE_PROMPT,
    SYSTEM_PROMPT,
)
from app.utils.logging import get_logger
from app.utils.timecodes import TranscriptSegment, seconds_to_youtube_chapter

log = get_logger(__name__)

# Regex to find the first top-level JSON object or array in a string
_JSON_BLOCK_RE = re.compile(r"(\{[\s\S]*\}|\[[\s\S]*\])")


@dataclass
class Summary:
    """Structured summary output."""

    tldr: str
    key_points: list[str]
    quotes: list[dict]
    resources: list[str]
    raw: dict


@dataclass
class Chapter:
    """A single chapter with timestamp."""

    start_time: str
    title: str
    description: str
    keywords: list[str]


@dataclass
class SEOData:
    """SEO metadata."""

    titles: list[str]
    description: str
    tags: list[str]
    hashtags: list[str]


def _call_llm(
    system_prompt: str,
    user_prompt: str,
    settings: Settings | None = None,
    json_mode: bool = True,
    usage_accumulator: dict | None = None,
) -> str:
    """Call the configured LLM provider.

    Args:
        system_prompt: System message.
        user_prompt: User message with actual content.
        settings: Application settings. Uses defaults if None.
        json_mode: Whether to request JSON output.

    Returns:
        LLM response text.
    """
    if settings is None:
        settings = get_settings()

    provider = settings.llm.provider.lower()
    model = settings.llm.model
    temperature = settings.llm.temperature
    max_tokens = settings.llm.max_tokens

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    log.info("calling_llm", provider=provider, model=model, prompt_length=len(user_prompt))

    if provider == "openai":
        content, usage = _call_openai(messages, model, temperature, max_tokens, json_mode)
    elif provider == "anthropic":
        content, usage = _call_anthropic(system_prompt, user_prompt, model, temperature, max_tokens)
    else:
        raise ValueError(f"Unsupported LLM provider: {provider}")

    if usage_accumulator is not None:
        usage_accumulator["prompt_tokens"] = usage_accumulator.get("prompt_tokens", 0) + usage["prompt_tokens"]
        usage_accumulator["completion_tokens"] = usage_accumulator.get("completion_tokens", 0) + usage["completion_tokens"]
        usage_accumulator["total_tokens"] = usage_accumulator.get("total_tokens", 0) + usage["total_tokens"]

    return content


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=30))
def _call_openai(
    messages: list[dict],
    model: str,
    temperature: float,
    max_tokens: int,
    json_mode: bool,
) -> tuple[str, dict]:
    """Call OpenAI API."""
    from openai import OpenAI

    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

    kwargs = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    response = client.chat.completions.create(**kwargs)
    content = response.choices[0].message.content

    log.info(
        "openai_response",
        model=model,
        prompt_tokens=response.usage.prompt_tokens,
        completion_tokens=response.usage.completion_tokens,
        total_tokens=response.usage.total_tokens,
    )

    usage = {
        "prompt_tokens": response.usage.prompt_tokens,
        "completion_tokens": response.usage.completion_tokens,
        "total_tokens": response.usage.total_tokens,
    }

    return content, usage


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=30))
def _call_anthropic(
    system_prompt: str,
    user_prompt: str,
    model: str,
    temperature: float,
    max_tokens: int,
) -> tuple[str, dict]:
    """Call Anthropic Claude API."""
    import anthropic

    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

    response = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        temperature=temperature,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}],
    )

    content = response.content[0].text

    log.info(
        "anthropic_response",
        model=model,
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
    )

    usage = {
        "prompt_tokens": response.usage.input_tokens,
        "completion_tokens": response.usage.output_tokens,
        "total_tokens": response.usage.input_tokens + response.usage.output_tokens,
    }

    return content, usage


def _parse_json_response(response_text: str) -> dict | list:
    """Parse JSON from LLM response with fallback recovery.

    Tries in order:
      1. Direct ``json.loads`` (after stripping markdown fences).
      2. Regex extraction of the first ``{…}`` or ``[…]`` block.

    Args:
        response_text: Raw LLM response.

    Returns:
        Parsed JSON data.

    Raises:
        ValueError: If no valid JSON can be recovered.
    """
    text = response_text.strip()

    # Remove markdown code block wrapper if present
    if text.startswith("```"):
        lines = text.split("\n")
        if lines[-1].strip() == "```":
            lines = lines[1:-1]
        else:
            lines = lines[1:]
        text = "\n".join(lines)

    # 1) Try direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # 2) Fallback: extract first {…} or […] block via regex
    match = _JSON_BLOCK_RE.search(text)
    if match:
        try:
            result = json.loads(match.group(1))
            log.warning(
                "json_recovered_via_regex",
                original_length=len(text),
                extracted_length=len(match.group(1)),
            )
            return result
        except json.JSONDecodeError:
            pass

    raise ValueError(
        f"Could not parse JSON from LLM response (length={len(response_text)}). "
        f"First 200 chars: {response_text[:200]!r}"
    )


def generate_summary(
    segments: list[TranscriptSegment],
    title: str = "",
    source: str = "",
    settings: Settings | None = None,
    usage_accumulator: dict | None = None,
) -> Summary:
    """Generate a structured summary from transcript segments.

    Args:
        segments: Cleaned transcript segments.
        title: Content title.
        source: Content source (URL or filename).
        settings: Application settings.

    Returns:
        Summary dataclass with structured data.
    """
    if settings is None:
        settings = get_settings()

    transcript_text = " ".join(seg.text for seg in segments)

    system = SYSTEM_PROMPT.format(language=settings.language)
    prompt = SUMMARIZE_PROMPT.format(
        title=title,
        source=source,
        language=settings.language,
        transcript_text=transcript_text[:15000],  # Cap for token limits
    )

    response = _call_llm(system, prompt, settings, json_mode=True, usage_accumulator=usage_accumulator)
    data = _parse_json_response(response)

    summary = Summary(
        tldr=data.get("tldr", ""),
        key_points=data.get("key_points", []),
        quotes=data.get("quotes", []),
        resources=data.get("resources", []),
        raw=data,
    )

    log.info(
        "summary_generated",
        tldr_length=len(summary.tldr),
        key_points=len(summary.key_points),
        quotes=len(summary.quotes),
    )

    return summary


def generate_chapters(
    segments: list[TranscriptSegment],
    title: str = "",
    duration: float = 0,
    settings: Settings | None = None,
    usage_accumulator: dict | None = None,
) -> list[Chapter]:
    """Generate YouTube-style chapters from transcript.

    Args:
        segments: Transcript segments with timestamps.
        title: Content title.
        duration: Total duration in seconds.
        settings: Application settings.

    Returns:
        List of Chapter objects.
    """
    if settings is None:
        settings = get_settings()

    # Build transcript text with timestamps
    transcript_lines = []
    for seg in segments:
        timestamp = seconds_to_youtube_chapter(seg.start)
        transcript_lines.append(f"[{timestamp}] {seg.text}")
    transcript_with_timestamps = "\n".join(transcript_lines)

    duration_str = seconds_to_youtube_chapter(duration) if duration > 0 else "unknown"

    system = SYSTEM_PROMPT.format(language=settings.language)
    prompt = CHAPTERS_PROMPT.format(
        title=title,
        duration=duration_str,
        language=settings.language,
        transcript_with_timestamps=transcript_with_timestamps[:15000],
    )

    response = _call_llm(system, prompt, settings, json_mode=True, usage_accumulator=usage_accumulator)
    data = _parse_json_response(response)

    chapters = []
    if isinstance(data, list):
        chapter_list = data
    else:
        chapter_list = data.get("chapters", data.get("data", []))

    for item in chapter_list:
        chapters.append(
            Chapter(
                start_time=item.get("start_time", "0:00"),
                title=item.get("title", ""),
                description=item.get("description", ""),
                keywords=item.get("keywords", []),
            )
        )

    log.info("chapters_generated", count=len(chapters))
    return chapters


def generate_seo(
    segments: list[TranscriptSegment],
    summary: Summary,
    title: str = "",
    settings: Settings | None = None,
    usage_accumulator: dict | None = None,
) -> SEOData:
    """Generate SEO-optimized metadata.

    Args:
        segments: Transcript segments.
        summary: Previously generated summary.
        title: Original content title.
        settings: Application settings.

    Returns:
        SEOData with titles, description, tags, hashtags.
    """
    if settings is None:
        settings = get_settings()

    transcript_text = " ".join(seg.text for seg in segments)

    system = SYSTEM_PROMPT.format(language=settings.language)
    prompt = SEO_PROMPT.format(
        title=title,
        summary=summary.tldr,
        language=settings.language,
        tone=settings.seo.tone,
        target_keywords=", ".join(settings.seo.target_keywords),
        transcript_excerpt=transcript_text[:8000],
        num_titles=settings.seo.num_title_options,
        num_tags=settings.seo.num_tags,
        num_hashtags=settings.seo.num_hashtags,
    )

    response = _call_llm(system, prompt, settings, json_mode=True, usage_accumulator=usage_accumulator)
    data = _parse_json_response(response)

    seo = SEOData(
        titles=data.get("titles", []),
        description=data.get("description", ""),
        tags=data.get("tags", []),
        hashtags=data.get("hashtags", []),
    )

    log.info(
        "seo_generated",
        titles=len(seo.titles),
        tags=len(seo.tags),
        hashtags=len(seo.hashtags),
    )

    return seo


def generate_blog(
    segments: list[TranscriptSegment],
    summary: Summary,
    chapters: list[Chapter],
    title: str = "",
    settings: Settings | None = None,
    usage_accumulator: dict | None = None,
) -> str:
    """Generate a blog post from transcript content.

    Args:
        segments: Transcript segments.
        summary: Previously generated summary.
        chapters: Generated chapters.
        title: Content title.
        settings: Application settings.

    Returns:
        Blog post in Markdown format.
    """
    if settings is None:
        settings = get_settings()

    transcript_text = " ".join(seg.text for seg in segments)
    chapters_text = "\n".join(
        f"- {ch.start_time} {ch.title}: {ch.description}" for ch in chapters
    )

    system = SYSTEM_PROMPT.format(language=settings.language)
    prompt = BLOG_PROMPT.format(
        title=title,
        summary=summary.tldr,
        chapters=chapters_text,
        language=settings.language,
        tone=settings.seo.tone,
        transcript_text=transcript_text[:15000],
    )

    blog_content = _call_llm(system, prompt, settings, json_mode=False, usage_accumulator=usage_accumulator)

    # Clean up any markdown code block wrappers
    if blog_content.startswith("```markdown"):
        lines = blog_content.split("\n")
        if lines[-1].strip() == "```":
            blog_content = "\n".join(lines[1:-1])
        else:
            blog_content = "\n".join(lines[1:])

    log.info("blog_generated", length=len(blog_content), words=len(blog_content.split()))
    return blog_content
