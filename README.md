# 🎙️ Podcast/YouTube Automation

**Transcribe → Summarize → SEO → Publish** — automated pipeline for podcast and YouTube content.

## Features

- 📥 **Ingest**: YouTube (yt-dlp), local files, Google Drive, Dropbox
- 🎵 **Audio Processing**: ffmpeg extraction (WAV 16kHz mono), loudness normalization
- 🎙️ **Transcription**: OpenAI Whisper API (`gpt-4o-transcribe`) or local `faster-whisper`
- 🧠 **NLP/AI**: Summary, chapters, SEO metadata, blog post generation
- 📺 **Publish**: YouTube, WordPress, Notion, Slack, Email notifications
- 🖥️ **Web UI**: User-friendly Gradio interface for running and viewing outputs
- 📄 **Output**: SRT/VTT/JSON transcripts, Markdown notes/blog, JSON metadata

## Quick Start

### 1. Install

```bash
# Clone the repo
git clone <your-repo-url>
cd podcast_youtube_automation

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # macOS/Linux

# Install dependencies
pip install -e ".[dev]"
```

### 2. Configure

```bash
# Copy env template and fill in your API keys
cp .env.example .env

# Edit configs/settings.yaml for defaults (language, output formats, destinations)
# Run the Web UI (Gradio)
python -m app.ui
```

### 3. Run (CLI)

```bash
# Process a YouTube video (full pipeline)
python -m app.main process "https://youtube.com/watch?v=YOUR_VIDEO_ID"

# Process a local file
python -m app.main process ./input/episode.mp3

# Dry run (skip publishing)
python -m app.main process "https://youtube.com/watch?v=xxx" --dry-run

# Run specific steps only
python -m app.main process ./input/ep.mp3 --steps ingest,transcribe

# Override settings
python -m app.main process video.mp4 --stt-method local --language en
```

## Pipeline Steps

| Step | Description | Output Files |
|------|------------|-------------|
| 1. **Ingest** | Download/import media, extract metadata | `media_info.json` |
| 2. **Transcribe** | Audio extraction + STT | `transcript.srt`, `.vtt`, `.json`, `audio.wav` |
| 3. **NLP** | Summary, chapters, SEO, blog | `summary.json`, `chapters.json`, `youtube.json`, `notes.md`, `blog.md` |
| 4. **Publish** | YouTube/WordPress/Notion + notifications | `report.json` |

## Output Structure

```
outputs/2026-03-19-episode-title/
├── media_info.json       # Source metadata
├── audio.wav             # Extracted audio (16kHz mono)
├── transcript.srt        # SRT subtitles
├── transcript.vtt        # WebVTT subtitles
├── transcript.json       # JSON with timestamps
├── summary.json          # TL;DR, key points, quotes
├── chapters.json         # YouTube chapters
├── youtube.json          # SEO: titles, description, tags
├── notes.md              # Show notes (Markdown)
├── blog.md               # Blog post (Markdown)
└── report.json           # Execution report
```

## Configuration

### Environment Variables (`.env`)

| Variable | Description |
|----------|------------|
| `OPENAI_API_KEY` | OpenAI API key (Whisper + GPT) |
| `ANTHROPIC_API_KEY` | Anthropic API key (Claude) |
| `YOUTUBE_CLIENT_ID` | YouTube OAuth2 client ID |
| `YOUTUBE_CLIENT_SECRET` | YouTube OAuth2 client secret |
| `WORDPRESS_URL` | WordPress site URL |
| `WORDPRESS_USER` | WordPress username |
| `WORDPRESS_APP_PASSWORD` | WordPress application password |
| `NOTION_TOKEN` | Notion integration token |
| `NOTION_DATABASE_ID` | Notion target database ID |
| `SLACK_WEBHOOK_URL` | Slack incoming webhook |
| `GMAIL_USER` | Gmail address for notifications |
| `GMAIL_PASSWORD` | Gmail app password |
| `EMAIL_TO` | Notification recipient email |

### Settings (`configs/settings.yaml`)

Key settings:
- `language`: Default language (`pt`, `en`)
- `stt.method`: `api` (OpenAI) or `local` (faster-whisper)
- `llm.provider`: `openai` or `anthropic`
- `llm.model`: Model name (e.g., `gpt-4o`, `claude-sonnet-4-20250514`)
- `destinations`: Enable/disable YouTube, WordPress, Notion, Slack, Email
- `seo`: Tone, keywords, tag/title counts
- `publish.schedule`: ISO 8601 datetime for scheduled publishing

## Docker

```bash
# Build
docker-compose build

# Run
docker-compose run podcast-auto process "https://youtube.com/watch?v=xxx"

# Run with dry-run
docker-compose run podcast-auto process "/app/input/episode.mp3" --dry-run
```

## Testing

```bash
# Run all tests
python -m pytest tests/ -v

# Run specific test file
python -m pytest tests/test_transcript.py -v

# Run with coverage
python -m pytest tests/ --cov=app --cov-report=html
```

## API Costs (per 1-hour episode)

| Service | Cost |
|---------|------|
| Whisper API (gpt-4o-transcribe) | ~$0.36 |
| GPT-4o (NLP generation) | ~$0.10–$0.50 |
| **Total** | **~$0.50–$0.90** |

## License

MIT
