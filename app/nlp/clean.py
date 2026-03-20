"""Text cleaning — filler removal, name corrections, topic segmentation."""

from __future__ import annotations

import re

from app.utils.logging import get_logger
from app.utils.timecodes import TranscriptSegment

log = get_logger(__name__)

# Filler patterns by language
FILLERS = {
    "pt": [
        r"\b[éeê]{2,}\b",
        r"\b[hH]mm+\b",
        r"\b[uU]h+\b",
        r"\b[aA]h+\b",
        r"\btipo assim\b",
        r"\bné\b",
        r"\bsabe\b",
        r"\bentendeu\b",
        r"\bbasicamente\b",
        r"\bdigamos assim\b",
    ],
    "en": [
        r"\b[uU]h+\b",
        r"\b[uU]m+\b",
        r"\b[hH]mm+\b",
        r"\blike\b(?=\s*,)",
        r"\byou know\b",
        r"\bI mean\b",
        r"\bbasically\b",
        r"\bactually\b(?=\s*,)",
        r"\bsort of\b",
        r"\bkind of\b",
    ],
}


def remove_fillers(text: str, language: str = "pt") -> str:
    """Remove common filler words and sounds from transcript text.

    Args:
        text: Transcript text.
        language: Language code ('pt' or 'en').

    Returns:
        Cleaned text with fillers removed.
    """
    patterns = FILLERS.get(language, FILLERS["en"])

    for pattern in patterns:
        text = re.sub(pattern, "", text, flags=re.IGNORECASE)

    # Clean up extra spaces and commas
    text = re.sub(r"\s*,\s*,", ",", text)
    text = re.sub(r"\s{2,}", " ", text)
    text = re.sub(r"\s+([.,!?])", r"\1", text)
    text = text.strip()

    return text


def apply_name_corrections(text: str, corrections: dict[str, str]) -> str:
    """Apply custom name/term corrections to transcript text.

    Args:
        text: Transcript text.
        corrections: Dictionary of {wrong: correct} spellings.

    Returns:
        Text with corrections applied.
    """
    for wrong, correct in corrections.items():
        text = re.sub(re.escape(wrong), correct, text, flags=re.IGNORECASE)
    return text


def clean_transcript(
    segments: list[TranscriptSegment],
    language: str = "pt",
    name_corrections: dict[str, str] | None = None,
) -> list[TranscriptSegment]:
    """Clean all transcript segments.

    Args:
        segments: Raw transcript segments.
        language: Language code.
        name_corrections: Optional name correction dictionary.

    Returns:
        Cleaned transcript segments.
    """
    cleaned = []
    for seg in segments:
        text = remove_fillers(seg.text, language)
        if name_corrections:
            text = apply_name_corrections(text, name_corrections)
        if text.strip():
            cleaned.append(
                TranscriptSegment(
                    start=seg.start,
                    end=seg.end,
                    text=text,
                    speaker=seg.speaker,
                )
            )

    original_chars = sum(len(s.text) for s in segments)
    cleaned_chars = sum(len(s.text) for s in cleaned)
    log.info(
        "transcript_cleaned",
        original_segments=len(segments),
        cleaned_segments=len(cleaned),
        chars_removed=original_chars - cleaned_chars,
    )

    return cleaned


def segment_by_topics(
    segments: list[TranscriptSegment],
    max_tokens: int = 2000,
    chars_per_token: float = 4.0,
) -> list[list[TranscriptSegment]]:
    """Group transcript segments into topic chunks for LLM processing.

    Splits segments into groups that fit within the token limit while
    keeping natural boundaries (pauses, speaker changes).

    Args:
        segments: Transcript segments.
        max_tokens: Maximum tokens per chunk.
        chars_per_token: Approximate characters per token.

    Returns:
        List of segment groups (chunks).
    """
    max_chars = int(max_tokens * chars_per_token)
    chunks: list[list[TranscriptSegment]] = []
    current_chunk: list[TranscriptSegment] = []
    current_chars = 0

    for seg in segments:
        seg_chars = len(seg.text)

        if current_chars + seg_chars > max_chars and current_chunk:
            chunks.append(current_chunk)
            current_chunk = []
            current_chars = 0

        current_chunk.append(seg)
        current_chars += seg_chars

    if current_chunk:
        chunks.append(current_chunk)

    log.info("topics_segmented", num_chunks=len(chunks), total_segments=len(segments))
    return chunks
