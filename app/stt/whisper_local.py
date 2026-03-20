"""Local Whisper transcription using faster-whisper."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from app.utils.logging import get_logger
from app.utils.timecodes import TranscriptSegment

log = get_logger(__name__)


def transcribe_local(
    audio_path: str | Path,
    model: str = "large-v3",
    language: Optional[str] = None,
    device: str = "auto",
    compute_type: str = "float16",
    beam_size: int = 5,
    vad_filter: bool = True,
) -> list[TranscriptSegment]:
    """Transcribe audio using faster-whisper (local model).

    Args:
        audio_path: Path to the audio file.
        model: Whisper model size (tiny, base, small, medium, large-v3).
        language: Language code (e.g., 'pt', 'en'). None for auto-detect.
        device: Device to use ('cpu', 'cuda', 'auto').
        compute_type: Computation type ('float16', 'int8', 'float32').
        beam_size: Beam search size.
        vad_filter: Whether to use VAD for better segmentation.

    Returns:
        List of TranscriptSegment objects with timestamps.
    """
    from faster_whisper import WhisperModel

    audio_path = Path(audio_path)
    if not audio_path.exists():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    log.info(
        "transcribing_local",
        file=str(audio_path),
        model=model,
        language=language,
        device=device,
    )

    whisper_model = WhisperModel(
        model,
        device=device,
        compute_type=compute_type,
    )

    transcribe_kwargs = {
        "beam_size": beam_size,
        "vad_filter": vad_filter,
        "vad_parameters": {
            "min_silence_duration_ms": 500,
        },
    }
    if language:
        transcribe_kwargs["language"] = language

    raw_segments, info = whisper_model.transcribe(str(audio_path), **transcribe_kwargs)

    segments = []
    for seg in raw_segments:
        segments.append(
            TranscriptSegment(
                start=seg.start,
                end=seg.end,
                text=seg.text,
            )
        )

    log.info(
        "local_transcription_complete",
        segments=len(segments),
        language=info.language,
        language_probability=round(info.language_probability, 3),
        duration=round(info.duration, 1),
        total_chars=sum(len(s.text) for s in segments),
    )

    return segments
