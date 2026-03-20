"""OpenAI Whisper API transcription (whisper-1 / gpt-4o-transcribe)."""

from __future__ import annotations

import os
from pathlib import Path

from openai import BadRequestError
from tenacity import retry, retry_if_not_exception_type, stop_after_attempt, wait_exponential

from app.utils.logging import get_logger
from app.utils.timecodes import TranscriptSegment

log = get_logger(__name__)

# Maximum file size for Whisper API (25 MB)
MAX_FILE_SIZE_MB = 25

# Models that support verbose_json with timestamps
VERBOSE_JSON_MODELS = {"whisper-1"}


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    retry=retry_if_not_exception_type(BadRequestError),  # Don't retry 400 errors
)
def transcribe_api(
    audio_path: str | Path,
    model: str = "whisper-1",
    language: str | None = None,
    prompt: str | None = None,
) -> list[TranscriptSegment]:
    """Transcribe audio using OpenAI Whisper API.

    Uses whisper-1 by default for full timestamp support (verbose_json).
    Also supports gpt-4o-transcribe (higher accuracy, no timestamps per segment).

    Args:
        audio_path: Path to the audio file (WAV, MP3, M4A, etc.).
        model: Whisper model to use (default: whisper-1).
        language: Language code (e.g., 'pt', 'en'). None for auto-detect.
        prompt: Optional prompt to guide transcription style.

    Returns:
        List of TranscriptSegment objects with timestamps.

    Raises:
        openai.APIError: If the API call fails after retries.
        FileNotFoundError: If the audio file doesn't exist.
    """
    from openai import OpenAI

    audio_path = Path(audio_path)
    if not audio_path.exists():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    file_size_mb = audio_path.stat().st_size / (1024 * 1024)
    log.info(
        "transcribing_api",
        file=str(audio_path),
        model=model,
        language=language,
        file_size_mb=round(file_size_mb, 2),
    )

    if file_size_mb > MAX_FILE_SIZE_MB:
        log.warning(
            "file_too_large_splitting",
            size_mb=round(file_size_mb, 2),
            max_mb=MAX_FILE_SIZE_MB,
        )
        return _transcribe_chunks(audio_path, model, language, prompt)

    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

    # Choose response_format based on model capabilities
    if model in VERBOSE_JSON_MODELS:
        response_format = "verbose_json"
    else:
        response_format = "json"

    kwargs = {
        "model": model,
        "response_format": response_format,
    }
    if language:
        kwargs["language"] = language
    # prompt is only supported by whisper-1
    if prompt and model in VERBOSE_JSON_MODELS:
        kwargs["prompt"] = prompt

    try:
        with open(audio_path, "rb") as f:
            response = client.audio.transcriptions.create(file=f, **kwargs)
    except BadRequestError as e:
        log.error(
            "whisper_api_bad_request",
            model=model,
            error=str(e),
            response_format=response_format,
        )
        raise

    segments = _parse_response(response, model)

    detected_lang = getattr(response, "language", language or "unknown")
    log.info(
        "transcription_complete",
        model=model,
        segments=len(segments),
        language=detected_lang,
        total_chars=sum(len(s.text) for s in segments),
    )

    return segments


def _parse_response(response, model: str) -> list[TranscriptSegment]:
    """Parse API response into TranscriptSegment list.

    Handles both verbose_json (whisper-1 with segment timestamps) and
    plain json (gpt-4o-transcribe with text only).
    """
    segments = []

    # verbose_json response has .segments with timestamps
    if hasattr(response, "segments") and response.segments:
        for seg in response.segments:
            start = seg.start if hasattr(seg, "start") else seg.get("start", 0)
            end = seg.end if hasattr(seg, "end") else seg.get("end", 0)
            text = seg.text if hasattr(seg, "text") else seg.get("text", "")
            segments.append(TranscriptSegment(start=start, end=end, text=text))
    elif hasattr(response, "text") and response.text:
        # json/text response: single block with no timestamps
        # Split into sentences for better granularity
        text = response.text.strip()
        if text:
            sentences = _split_into_sentences(text)
            for sent in sentences:
                segments.append(TranscriptSegment(start=0.0, end=0.0, text=sent))

    return segments


def _split_into_sentences(text: str) -> list[str]:
    """Split text into sentences for models that don't provide timestamps."""
    import re

    # Split on sentence-ending punctuation followed by space or end
    sentences = re.split(r'(?<=[.!?])\s+', text)
    return [s.strip() for s in sentences if s.strip()]


def _transcribe_chunks(
    audio_path: Path,
    model: str,
    language: str | None,
    prompt: str | None,
) -> list[TranscriptSegment]:
    """Split large audio files and transcribe each chunk.

    Uses ffmpeg to split into chunks smaller than 25 MB, transcribes each,
    and merges the segments with adjusted timestamps.

    Args:
        audio_path: Path to the large audio file.
        model: Whisper model name.
        language: Language code or None.
        prompt: Optional transcription prompt.

    Returns:
        Merged list of TranscriptSegment objects.
    """
    import subprocess
    import tempfile

    from app.media.audio import get_media_duration

    duration = get_media_duration(audio_path)
    # Estimate chunk duration based on file size vs limit
    file_size_mb = audio_path.stat().st_size / (1024 * 1024)
    num_chunks = int(file_size_mb / (MAX_FILE_SIZE_MB * 0.8)) + 1
    chunk_duration = duration / num_chunks

    log.info(
        "splitting_audio",
        total_duration=round(duration, 1),
        num_chunks=num_chunks,
        chunk_duration=round(chunk_duration, 1),
    )

    all_segments = []

    with tempfile.TemporaryDirectory() as tmp_dir:
        for i in range(num_chunks):
            start_time = i * chunk_duration
            chunk_path = Path(tmp_dir) / f"chunk_{i:03d}.wav"

            cmd = [
                "ffmpeg",
                "-i", str(audio_path),
                "-ss", str(start_time),
                "-t", str(chunk_duration),
                "-acodec", "pcm_s16le",
                "-ar", "16000",
                "-ac", "1",
                "-y",
                str(chunk_path),
            ]
            subprocess.run(cmd, capture_output=True, check=True)

            log.info("transcribing_chunk", chunk=i + 1, total=num_chunks)
            chunk_segments = transcribe_api(
                chunk_path, model=model, language=language, prompt=prompt
            )

            # Adjust timestamps by chunk offset
            for seg in chunk_segments:
                seg.start += start_time
                seg.end += start_time
                all_segments.append(seg)

    log.info("chunks_merged", total_segments=len(all_segments))
    return all_segments
