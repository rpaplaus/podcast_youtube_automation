"""Tests for YouTube publishing module (mocked API)."""

import json
import pytest
from unittest.mock import patch, MagicMock
from pathlib import Path

from app.publish.youtube import format_youtube_description, _extract_video_id


class TestYoutubeDescription:
    """Test YouTube description formatting."""

    def test_description_with_chapters(self):
        chapters = [
            {"start_time": "0:00", "title": "Introduction"},
            {"start_time": "2:30", "title": "Main Topic"},
            {"start_time": "5:00", "title": "Conclusion"},
        ]
        result = format_youtube_description("Test description", chapters)

        assert "Test description" in result
        assert "⏱️ Chapters:" in result
        assert "0:00 Introduction" in result
        assert "2:30 Main Topic" in result
        assert "5:00 Conclusion" in result

    def test_description_without_chapters(self):
        result = format_youtube_description("Just a description", [])
        assert "Just a description" in result
        assert "Chapters" not in result

    def test_description_with_links(self):
        result = format_youtube_description("Desc", [], links=["https://example.com"])
        assert "🔗 Links:" in result
        assert "https://example.com" in result


class TestVideoIdExtraction:
    """Test YouTube video ID extraction from URLs."""

    def test_standard_url(self):
        assert _extract_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"

    def test_short_url(self):
        assert _extract_video_id("https://youtu.be/dQw4w9WgXcQ") == "dQw4w9WgXcQ"

    def test_embed_url(self):
        assert _extract_video_id("https://www.youtube.com/v/dQw4w9WgXcQ") == "dQw4w9WgXcQ"

    def test_invalid_url(self):
        assert _extract_video_id("https://example.com") is None

    def test_empty_url(self):
        assert _extract_video_id("") is None


class TestYoutubePublish:
    """Test YouTube publishing with mocked API."""

    @patch("app.publish.youtube.authenticate_youtube")
    def test_update_metadata(self, mock_auth):
        mock_service = MagicMock()
        mock_auth.return_value = mock_service
        mock_service.videos().update().execute.return_value = {
            "id": "test123",
            "snippet": {"title": "Updated Title"},
        }

        from app.publish.youtube import update_video_metadata

        result = update_video_metadata(
            video_id="test123",
            title="Updated Title",
            description="Updated Description",
            tags=["tag1", "tag2"],
        )

        assert result["id"] == "test123"
        mock_service.videos().update.assert_called()

    @patch("app.publish.youtube.update_video_metadata")
    def test_update_from_outputs(self, mock_update, tmp_output_dir):
        mock_update.return_value = {"id": "dQw4w9WgXcQ"}

        # Create test output files
        seo_data = {
            "titles": ["Test Title"],
            "description": "Test description",
            "tags": ["tag1"],
            "hashtags": ["#test"],
        }
        (tmp_output_dir / "youtube.json").write_text(json.dumps(seo_data))
        (tmp_output_dir / "chapters.json").write_text(json.dumps([
            {"start_time": "0:00", "title": "Intro"},
        ]))
        (tmp_output_dir / "media_info.json").write_text(json.dumps({
            "title": "Original Title",
            "source_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        }))

        from app.config import Settings
        from app.publish.youtube import update_video_from_outputs

        settings = Settings()
        result = update_video_from_outputs(tmp_output_dir, settings)

        assert result is not None
        mock_update.assert_called_once()

    def test_prepared_output_no_video_id(self, tmp_output_dir):
        """When no video ID is available, should save prepared data."""
        seo_data = {
            "titles": ["Test Title"],
            "description": "Test description",
            "tags": ["tag1"],
            "hashtags": ["#test"],
        }
        (tmp_output_dir / "youtube.json").write_text(json.dumps(seo_data))
        (tmp_output_dir / "media_info.json").write_text(json.dumps({
            "title": "Local File",
            "source_url": "",
        }))

        from app.config import Settings
        from app.publish.youtube import update_video_from_outputs

        settings = Settings()
        result = update_video_from_outputs(tmp_output_dir, settings)

        assert result is None
        # Should have saved prepared data
        assert (tmp_output_dir / "youtube_prepared.json").exists()
