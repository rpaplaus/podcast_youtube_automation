"""Podcast/YouTube Automation — Configuration System.

Loads .env variables and settings.yaml into a validated Pydantic model.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field

# ── Constants ──
ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIGS_DIR = ROOT_DIR / "configs"
DEFAULT_SETTINGS_FILE = CONFIGS_DIR / "settings.yaml"
INPUT_DIR = ROOT_DIR / "input"
OUTPUTS_DIR = ROOT_DIR / "outputs"


# ── Pydantic Models ──
class TranscriptOutputs(BaseModel):
    transcript: list[str] = ["srt", "vtt", "json"]
    notes: str = "markdown"
    blog: str = "markdown"


class Destinations(BaseModel):
    youtube: bool = True
    wordpress: bool = False
    notion: bool = True
    notify_slack: bool = True
    notify_email: bool = True


class SEOConfig(BaseModel):
    tone: str = "profissional, acessível"
    target_keywords: list[str] = []
    num_title_options: int = 5
    num_tags: int = 20
    num_hashtags: int = 10


class TranslationConfig(BaseModel):
    enabled: bool = False
    to_en: bool = False


class PublishConfig(BaseModel):
    schedule: Optional[str] = None
    youtube_category: str = "22"
    wordpress_status: str = "draft"


class STTConfig(BaseModel):
    method: str = "api"
    api_model: str = "whisper-1"
    local_model: str = "large-v3"
    language: Optional[str] = None


class LLMConfig(BaseModel):
    provider: str = "openai"
    model: str = "gpt-4o"
    temperature: float = 0.3
    max_tokens: int = 4096


class AudioConfig(BaseModel):
    sample_rate: int = 16000
    channels: int = 1
    normalize_loudness: bool = True
    target_lufs: int = -16
    keep_wav: bool = False


class Settings(BaseModel):
    """Main application settings."""

    language: str = "pt"
    outputs: TranscriptOutputs = Field(default_factory=TranscriptOutputs)
    destinations: Destinations = Field(default_factory=Destinations)
    seo: SEOConfig = Field(default_factory=SEOConfig)
    translation: TranslationConfig = Field(default_factory=TranslationConfig)
    publish: PublishConfig = Field(default_factory=PublishConfig)
    stt: STTConfig = Field(default_factory=STTConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    audio: AudioConfig = Field(default_factory=AudioConfig)
    name_corrections: dict[str, str] = Field(default_factory=dict)


# ── Singleton ──
_settings: Optional[Settings] = None


def load_settings(config_path: str | Path | None = None) -> Settings:
    """Load settings from YAML file and environment variables."""
    global _settings

    # Load .env first
    env_path = ROOT_DIR / ".env"
    try:
        if env_path.exists():
            load_dotenv(env_path)
    except PermissionError:
        pass  # .env not accessible, rely on environment variables

    # Load YAML config
    yaml_path = Path(config_path) if config_path else DEFAULT_SETTINGS_FILE
    data = {}
    if yaml_path.exists():
        with open(yaml_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}

    # Environment overrides
    if os.getenv("STT_METHOD"):
        data.setdefault("stt", {})["method"] = os.getenv("STT_METHOD")
    if os.getenv("LLM_PROVIDER"):
        data.setdefault("llm", {})["provider"] = os.getenv("LLM_PROVIDER")
    if os.getenv("LLM_MODEL"):
        data.setdefault("llm", {})["model"] = os.getenv("LLM_MODEL")
    if os.getenv("LOG_LEVEL"):
        data["log_level"] = os.getenv("LOG_LEVEL")

    _settings = Settings(**data)
    return _settings


def get_settings() -> Settings:
    """Get the current settings (loads defaults if not initialized)."""
    global _settings
    if _settings is None:
        _settings = load_settings()
    return _settings
