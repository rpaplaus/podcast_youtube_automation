"""Speech-to-text modules."""

from app.stt.whisper_api import transcribe_api
from app.stt.whisper_local import transcribe_local


def transcribe(audio_path: str, method: str = "api", **kwargs):
    """Dispatch transcription to the appropriate backend.

    Args:
        audio_path: Path to the audio file.
        method: "api" for OpenAI Whisper API, "local" for faster-whisper.
        **kwargs: Additional arguments passed to the backend.

    Returns:
        List of TranscriptSegment objects.
    """
    if method == "local":
        return transcribe_local(audio_path, **kwargs)
    return transcribe_api(audio_path, **kwargs)
