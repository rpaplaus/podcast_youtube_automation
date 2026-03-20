"""Timecode conversion utilities for transcripts and YouTube chapters."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class TranscriptSegment:
    """A single segment of a transcript with timing information."""

    start: float  # seconds
    end: float  # seconds
    text: str
    speaker: Optional[str] = None


def seconds_to_srt_time(seconds: float) -> str:
    """Convert seconds to SRT timestamp format.

    Args:
        seconds: Time in seconds.

    Returns:
        SRT format string like '00:01:23,456'.
    """
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = round((seconds % 1) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def seconds_to_vtt_time(seconds: float) -> str:
    """Convert seconds to WebVTT timestamp format.

    Args:
        seconds: Time in seconds.

    Returns:
        VTT format string like '00:01:23.456'.
    """
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = round((seconds % 1) * 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"


def seconds_to_youtube_chapter(seconds: float) -> str:
    """Convert seconds to YouTube chapter format.

    Args:
        seconds: Time in seconds.

    Returns:
        YouTube format string like '1:23' or '1:01:23'.
    """
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def format_transcript_srt(segments: list[TranscriptSegment]) -> str:
    """Format transcript segments as SRT subtitle file.

    Args:
        segments: List of TranscriptSegment objects.

    Returns:
        SRT formatted string.
    """
    lines = []
    for i, seg in enumerate(segments, 1):
        lines.append(str(i))
        lines.append(f"{seconds_to_srt_time(seg.start)} --> {seconds_to_srt_time(seg.end)}")
        text = seg.text.strip()
        if seg.speaker:
            text = f"[{seg.speaker}] {text}"
        lines.append(text)
        lines.append("")
    return "\n".join(lines)


def format_transcript_vtt(segments: list[TranscriptSegment]) -> str:
    """Format transcript segments as WebVTT subtitle file.

    Args:
        segments: List of TranscriptSegment objects.

    Returns:
        VTT formatted string.
    """
    lines = ["WEBVTT", ""]
    for i, seg in enumerate(segments, 1):
        lines.append(str(i))
        lines.append(f"{seconds_to_vtt_time(seg.start)} --> {seconds_to_vtt_time(seg.end)}")
        text = seg.text.strip()
        if seg.speaker:
            text = f"<v {seg.speaker}>{text}"
        lines.append(text)
        lines.append("")
    return "\n".join(lines)


def format_transcript_json(segments: list[TranscriptSegment]) -> list[dict]:
    """Format transcript segments as JSON-serializable list.

    Args:
        segments: List of TranscriptSegment objects.

    Returns:
        List of dictionaries with segment data.
    """
    return [
        {
            "start": round(seg.start, 3),
            "end": round(seg.end, 3),
            "text": seg.text.strip(),
            **({"speaker": seg.speaker} if seg.speaker else {}),
        }
        for seg in segments
    ]


def get_full_transcript_text(segments: list[TranscriptSegment]) -> str:
    """Concatenate all segment texts into a single string.

    Args:
        segments: List of TranscriptSegment objects.

    Returns:
        Full transcript text.
    """
    return " ".join(seg.text.strip() for seg in segments)
