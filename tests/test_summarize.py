"""Tests for NLP summarization and content generation."""

import json
import pytest
from unittest.mock import patch, MagicMock

from app.config import Settings
from app.nlp.clean import remove_fillers, apply_name_corrections, clean_transcript
from app.utils.timecodes import TranscriptSegment


class TestFillerRemoval:
    """Test filler word removal."""

    def test_remove_pt_filler_ee(self):
        text = "Ééé então vamos começar"
        result = remove_fillers(text, "pt")
        assert "Ééé" not in result
        assert "começar" in result

    def test_remove_pt_filler_hmm(self):
        text = "Hmm eu acho que sim"
        result = remove_fillers(text, "pt")
        assert "Hmm" not in result

    def test_remove_en_filler_uh(self):
        text = "Uh I think so"
        result = remove_fillers(text, "en")
        assert "Uh " not in result
        assert "think" in result

    def test_remove_en_filler_you_know(self):
        text = "And you know the thing is"
        result = remove_fillers(text, "en")
        assert "you know" not in result

    def test_preserve_content(self):
        text = "This is a clean sentence without fillers."
        result = remove_fillers(text, "en")
        assert result == text

    def test_multiple_fillers(self):
        text = "Ééé hmm então vamos hmm falar"
        result = remove_fillers(text, "pt")
        assert "Ééé" not in result
        assert "hmm" not in result.lower()


class TestNameCorrections:
    """Test custom name corrections."""

    def test_simple_correction(self):
        text = "Today we have Jonh on the show"
        result = apply_name_corrections(text, {"Jonh": "John"})
        assert "John" in result
        assert "Jonh" not in result

    def test_case_insensitive(self):
        text = "using chatgpt for automation"
        result = apply_name_corrections(text, {"chatgpt": "ChatGPT"})
        assert "ChatGPT" in result

    def test_no_corrections(self):
        text = "Normal text here"
        result = apply_name_corrections(text, {})
        assert result == text


class TestCleanTranscript:
    """Test full transcript cleaning pipeline."""

    def test_clean_removes_fillers(self, sample_segments_pt):
        cleaned = clean_transcript(sample_segments_pt, language="pt")
        for seg in cleaned:
            assert "Ééé" not in seg.text
            assert "Hmm" not in seg.text

    def test_clean_preserves_timestamps(self, sample_segments_pt):
        cleaned = clean_transcript(sample_segments_pt, language="pt")
        assert len(cleaned) > 0
        for seg in cleaned:
            assert seg.start >= 0
            assert seg.end >= seg.start

    def test_clean_with_corrections(self):
        segments = [
            TranscriptSegment(start=0, end=5, text="Using chatgpt is great"),
        ]
        cleaned = clean_transcript(segments, "en", {"chatgpt": "ChatGPT"})
        assert cleaned[0].text == "Using ChatGPT is great"


class TestSummarizeStructure:
    """Test summarize output structure with mocked LLM."""

    @patch("app.nlp.summarize._call_llm")
    def test_summary_structure(self, mock_llm, sample_segments):
        mock_llm.return_value = json.dumps({
            "tldr": "This is a test summary.",
            "key_points": ["Point 1", "Point 2"],
            "quotes": [{"text": "Test quote", "start_time": "0:30"}],
            "resources": ["Resource 1"],
        })

        from app.nlp.summarize import generate_summary
        summary = generate_summary(sample_segments, "Test Title", "test.mp3", Settings())

        assert summary.tldr == "This is a test summary."
        assert len(summary.key_points) == 2
        assert len(summary.quotes) == 1
        assert len(summary.resources) == 1

    @patch("app.nlp.summarize._call_llm")
    def test_chapters_structure(self, mock_llm, sample_segments):
        mock_llm.return_value = json.dumps([
            {
                "start_time": "0:00",
                "title": "Introduction",
                "description": "Welcome and overview",
                "keywords": ["intro"],
            },
            {
                "start_time": "0:20",
                "title": "AI Impact",
                "description": "Discussing AI tools",
                "keywords": ["AI", "tools"],
            },
        ])

        from app.nlp.summarize import generate_chapters
        chapters = generate_chapters(sample_segments, "Test", 60.0, Settings())

        assert len(chapters) == 2
        assert chapters[0].start_time == "0:00"
        assert chapters[0].title == "Introduction"
        assert chapters[1].start_time == "0:20"

    @patch("app.nlp.summarize._call_llm")
    def test_seo_structure(self, mock_llm, sample_segments):
        mock_llm.return_value = json.dumps({
            "titles": ["Title 1", "Title 2"],
            "description": "Test description",
            "tags": ["tag1", "tag2"],
            "hashtags": ["#hash1", "#hash2"],
        })

        from app.nlp.summarize import generate_summary, generate_seo, Summary
        summary = Summary(
            tldr="Test", key_points=[], quotes=[], resources=[], raw={}
        )
        seo = generate_seo(sample_segments, summary, "Test", Settings())

        assert len(seo.titles) == 2
        assert len(seo.tags) == 2
        assert seo.description == "Test description"

    @patch("app.nlp.summarize._call_llm")
    def test_blog_generation(self, mock_llm, sample_segments):
        mock_llm.return_value = "# Test Blog Post\n\n## Introduction\n\nThis is a test blog post.\n\n> Great quote here\n\n## Conclusion\n\nThanks for reading!"

        from app.nlp.summarize import generate_blog, Summary, Chapter
        summary = Summary(tldr="Test", key_points=[], quotes=[], resources=[], raw={})
        chapters = [Chapter(start_time="0:00", title="Intro", description="", keywords=[])]
        blog = generate_blog(sample_segments, summary, chapters, "Test", Settings())

        assert "# Test Blog Post" in blog
        assert "## Introduction" in blog
        assert "> Great quote" in blog


class TestChapterValidation:
    """Test chapter timestamp validation."""

    @patch("app.nlp.summarize._call_llm")
    def test_chapters_sorted(self, mock_llm, sample_segments):
        mock_llm.return_value = json.dumps([
            {"start_time": "0:00", "title": "Start", "description": "", "keywords": []},
            {"start_time": "1:30", "title": "Middle", "description": "", "keywords": []},
            {"start_time": "3:00", "title": "End", "description": "", "keywords": []},
        ])

        from app.nlp.summarize import generate_chapters
        chapters = generate_chapters(sample_segments, "Test", 180.0, Settings())

        times = [ch.start_time for ch in chapters]
        assert times == sorted(times)

    @patch("app.nlp.summarize._call_llm")
    def test_first_chapter_at_zero(self, mock_llm, sample_segments):
        mock_llm.return_value = json.dumps([
            {"start_time": "0:00", "title": "Start", "description": "", "keywords": []},
        ])

        from app.nlp.summarize import generate_chapters
        chapters = generate_chapters(sample_segments, "Test", 60.0, Settings())

        assert chapters[0].start_time == "0:00"
