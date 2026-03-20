"""Shared test fixtures."""

import pytest
from app.utils.timecodes import TranscriptSegment


@pytest.fixture
def sample_segments():
    """Sample transcript segments for testing."""
    return [
        TranscriptSegment(start=0.0, end=5.5, text="Hello and welcome to today's episode."),
        TranscriptSegment(start=5.5, end=12.3, text="Today we're going to talk about AI and productivity."),
        TranscriptSegment(start=12.3, end=20.0, text="First, let's discuss the impact of large language models."),
        TranscriptSegment(start=20.0, end=30.5, text="These tools have transformed how we work with content."),
        TranscriptSegment(start=30.5, end=45.0, text="One key insight is that automation reduces repetitive tasks by up to 80 percent."),
        TranscriptSegment(start=45.0, end=55.2, text="Thanks for listening. Don't forget to subscribe!"),
    ]


@pytest.fixture
def sample_segments_pt():
    """Sample Portuguese transcript segments."""
    return [
        TranscriptSegment(start=0.0, end=5.0, text="Olá e bem-vindos ao episódio de hoje."),
        TranscriptSegment(start=5.0, end=10.0, text="Hoje vamos falar sobre IA e produtividade."),
        TranscriptSegment(start=10.0, end=18.0, text="Ééé primeiro, vamos discutir o impacto dos modelos de linguagem."),
        TranscriptSegment(start=18.0, end=25.0, text="Hmm essas ferramentas transformaram como trabalhamos."),
    ]


@pytest.fixture
def mock_settings():
    """Mock application settings."""
    from app.config import Settings
    return Settings(
        language="pt",
        seo={"tone": "profissional", "target_keywords": ["IA", "podcast"]},
    )


@pytest.fixture
def tmp_output_dir(tmp_path):
    """Temporary output directory."""
    output_dir = tmp_path / "outputs" / "2026-03-19-test-episode"
    output_dir.mkdir(parents=True)
    return output_dir
