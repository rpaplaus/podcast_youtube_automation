"""Tests for transcript formatting and timecode utilities."""

import json
import pytest
from app.utils.timecodes import (
    TranscriptSegment,
    format_transcript_json,
    format_transcript_srt,
    format_transcript_vtt,
    seconds_to_srt_time,
    seconds_to_vtt_time,
    seconds_to_youtube_chapter,
    get_full_transcript_text,
)


class TestTimecodeConversion:
    """Test timecode format conversions."""

    def test_seconds_to_srt_time_zero(self):
        assert seconds_to_srt_time(0) == "00:00:00,000"

    def test_seconds_to_srt_time_simple(self):
        assert seconds_to_srt_time(83.456) == "00:01:23,456"

    def test_seconds_to_srt_time_hours(self):
        assert seconds_to_srt_time(3723.1) == "01:02:03,100"

    def test_seconds_to_vtt_time_zero(self):
        assert seconds_to_vtt_time(0) == "00:00:00.000"

    def test_seconds_to_vtt_time_simple(self):
        assert seconds_to_vtt_time(83.456) == "00:01:23.456"

    def test_seconds_to_youtube_chapter_short(self):
        assert seconds_to_youtube_chapter(83) == "1:23"

    def test_seconds_to_youtube_chapter_zero(self):
        assert seconds_to_youtube_chapter(0) == "0:00"

    def test_seconds_to_youtube_chapter_hours(self):
        assert seconds_to_youtube_chapter(3723) == "1:02:03"

    def test_seconds_to_youtube_chapter_ten_minutes(self):
        assert seconds_to_youtube_chapter(600) == "10:00"


class TestSRTFormat:
    """Test SRT subtitle formatting."""

    def test_format_srt_basic(self, sample_segments):
        srt = format_transcript_srt(sample_segments)
        lines = srt.strip().split("\n")

        # First segment index
        assert lines[0] == "1"
        # First timestamp line
        assert "-->" in lines[1]
        # First text
        assert "Hello and welcome" in lines[2]

    def test_format_srt_with_speaker(self):
        segments = [
            TranscriptSegment(start=0.0, end=5.0, text="Hello", speaker="Speaker 1"),
        ]
        srt = format_transcript_srt(segments)
        assert "[Speaker 1]" in srt

    def test_format_srt_numbering(self, sample_segments):
        srt = format_transcript_srt(sample_segments)
        # Should have sequential numbering
        assert "\n1\n" in "\n" + srt
        assert "\n2\n" in srt


class TestVTTFormat:
    """Test WebVTT subtitle formatting."""

    def test_format_vtt_header(self, sample_segments):
        vtt = format_transcript_vtt(sample_segments)
        assert vtt.startswith("WEBVTT")

    def test_format_vtt_timestamps(self, sample_segments):
        vtt = format_transcript_vtt(sample_segments)
        # VTT uses dots, not commas
        assert "." in vtt
        assert "-->" in vtt

    def test_format_vtt_with_speaker(self):
        segments = [
            TranscriptSegment(start=0.0, end=5.0, text="Hello", speaker="Host"),
        ]
        vtt = format_transcript_vtt(segments)
        assert "<v Host>" in vtt


class TestJSONFormat:
    """Test JSON transcript formatting."""

    def test_format_json_structure(self, sample_segments):
        data = format_transcript_json(sample_segments)
        assert isinstance(data, list)
        assert len(data) == len(sample_segments)

    def test_format_json_fields(self, sample_segments):
        data = format_transcript_json(sample_segments)
        first = data[0]
        assert "start" in first
        assert "end" in first
        assert "text" in first
        assert first["start"] == 0.0
        assert first["end"] == 5.5

    def test_format_json_speaker(self):
        segments = [
            TranscriptSegment(start=0.0, end=5.0, text="Hello", speaker="Host"),
        ]
        data = format_transcript_json(segments)
        assert data[0]["speaker"] == "Host"

    def test_format_json_no_speaker(self):
        segments = [
            TranscriptSegment(start=0.0, end=5.0, text="Hello"),
        ]
        data = format_transcript_json(segments)
        assert "speaker" not in data[0]

    def test_format_json_serializable(self, sample_segments):
        data = format_transcript_json(sample_segments)
        # Should be JSON-serializable
        json_str = json.dumps(data)
        assert json_str


class TestFullTranscriptText:
    """Test full transcript extraction."""

    def test_concatenation(self, sample_segments):
        text = get_full_transcript_text(sample_segments)
        assert "Hello and welcome" in text
        assert "subscribe" in text
        assert isinstance(text, str)

    def test_single_segment(self):
        segments = [TranscriptSegment(start=0.0, end=5.0, text="Only one segment")]
        text = get_full_transcript_text(segments)
        assert text == "Only one segment"
