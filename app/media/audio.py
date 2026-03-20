"""Audio processing with ffmpeg — extraction, normalization, and duration."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from app.utils.logging import get_logger

log = get_logger(__name__)


def extract_audio(
    input_path: str | Path,
    output_path: str | Path | None = None,
    sample_rate: int = 16000,
    channels: int = 1,
) -> Path:
    """Extract audio from a media file as WAV.

    Args:
        input_path: Path to the input media file.
        output_path: Path for the output WAV file. Auto-generated if None.
        sample_rate: Audio sample rate in Hz (default: 16000 for Whisper).
        channels: Number of audio channels (default: 1 for mono).

    Returns:
        Path to the extracted WAV audio file.

    Raises:
        subprocess.CalledProcessError: If ffmpeg fails.
        FileNotFoundError: If input file doesn't exist.
    """
    input_path = Path(input_path)
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    if output_path is None:
        output_path = input_path.with_suffix(".wav")
    output_path = Path(output_path)

    log.info(
        "extracting_audio",
        input=str(input_path),
        output=str(output_path),
        sample_rate=sample_rate,
        channels=channels,
    )

    cmd = [
        "ffmpeg",
        "-i", str(input_path),
        "-vn",  # no video
        "-acodec", "pcm_s16le",  # 16-bit PCM
        "-ar", str(sample_rate),
        "-ac", str(channels),
        "-y",  # overwrite
        str(output_path),
    ]

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        log.error("ffmpeg_extract_failed", stderr=result.stderr[-500:] if result.stderr else "")
        raise subprocess.CalledProcessError(result.returncode, cmd, result.stdout, result.stderr)

    log.info("audio_extracted", output=str(output_path), size_mb=round(output_path.stat().st_size / 1024 / 1024, 2))
    return output_path


def normalize_loudness(
    audio_path: str | Path,
    target_lufs: float = -16.0,
    output_path: str | Path | None = None,
) -> Path:
    """Normalize audio loudness using ffmpeg loudnorm filter.

    Args:
        audio_path: Path to input audio file.
        target_lufs: Target loudness in LUFS (default: -16).
        output_path: Path for normalized output. Overwrites input if None.

    Returns:
        Path to the normalized audio file.
    """
    audio_path = Path(audio_path)
    if output_path is None:
        output_path = audio_path.with_stem(audio_path.stem + "_normalized")
    output_path = Path(output_path)

    log.info("normalizing_loudness", input=str(audio_path), target_lufs=target_lufs)

    # Two-pass loudness normalization
    # Pass 1: Analyze
    analyze_cmd = [
        "ffmpeg",
        "-i", str(audio_path),
        "-af", f"loudnorm=I={target_lufs}:TP=-1.5:LRA=11:print_format=json",
        "-f", "null",
        "-",
    ]

    result = subprocess.run(analyze_cmd, capture_output=True, text=True)

    # Extract measured loudness from stderr
    stderr_lines = result.stderr.split("\n")
    json_start = None
    for i, line in enumerate(stderr_lines):
        if line.strip().startswith("{"):
            json_start = i
            break

    if json_start is not None:
        json_text = "\n".join(stderr_lines[json_start:])
        try:
            # Find the end of the JSON block
            brace_count = 0
            json_end = json_start
            for i, line in enumerate(stderr_lines[json_start:], json_start):
                brace_count += line.count("{") - line.count("}")
                if brace_count == 0:
                    json_end = i
                    break
            json_text = "\n".join(stderr_lines[json_start : json_end + 1])
            loudness_data = json.loads(json_text)
        except json.JSONDecodeError:
            log.warning("loudnorm_json_parse_failed", using_single_pass=True)
            loudness_data = None
    else:
        loudness_data = None

    # Pass 2: Apply normalization
    if loudness_data:
        measured_i = loudness_data.get("input_i", "-24.0")
        measured_tp = loudness_data.get("input_tp", "-1.0")
        measured_lra = loudness_data.get("input_lra", "11.0")
        measured_thresh = loudness_data.get("input_thresh", "-34.0")

        af = (
            f"loudnorm=I={target_lufs}:TP=-1.5:LRA=11:"
            f"measured_I={measured_i}:measured_TP={measured_tp}:"
            f"measured_LRA={measured_lra}:measured_thresh={measured_thresh}:"
            f"linear=true:print_format=summary"
        )
    else:
        af = f"loudnorm=I={target_lufs}:TP=-1.5:LRA=11"

    norm_cmd = [
        "ffmpeg",
        "-i", str(audio_path),
        "-af", af,
        "-ar", "16000",
        "-ac", "1",
        "-y",
        str(output_path),
    ]

    result = subprocess.run(norm_cmd, capture_output=True, text=True)
    if result.returncode != 0:
        log.error("ffmpeg_normalize_failed", stderr=result.stderr[-500:] if result.stderr else "")
        raise subprocess.CalledProcessError(result.returncode, norm_cmd, result.stdout, result.stderr)

    log.info("loudness_normalized", output=str(output_path))
    return output_path


def get_media_duration(path: str | Path) -> float:
    """Get the duration of a media file in seconds.

    Args:
        path: Path to the media file.

    Returns:
        Duration in seconds.
    """
    path = Path(path)
    cmd = [
        "ffprobe",
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        str(path),
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {path}: {result.stderr}")

    data = json.loads(result.stdout)
    duration = float(data.get("format", {}).get("duration", 0))
    return duration
