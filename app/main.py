"""CLI orchestrator — main pipeline entry point.

Usage:
    python -m app.main process <input> [--config settings.yaml] [--steps all]
    python -m app.main process https://youtube.com/watch?v=xxx
    python -m app.main process ./input/episode.mp3
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import click

from app.config import OUTPUTS_DIR, Settings, load_settings
from app.utils.logging import get_logger, setup_logging

log = get_logger(__name__)

VALID_STEPS = ["ingest", "transcribe", "nlp", "publish", "all"]


@click.group()
@click.option("--config", "-c", default=None, help="Path to settings.yaml config file.")
@click.option("--log-level", "-l", default=None, help="Log level (DEBUG, INFO, WARNING, ERROR).")
@click.pass_context
def cli(ctx, config, log_level):
    """Podcast/YouTube Automation — Transcribe → Summarize → SEO → Publish."""
    setup_logging(log_level)
    settings = load_settings(config)
    ctx.ensure_object(dict)
    ctx.obj["settings"] = settings


@cli.command()
@click.argument("input_source")
@click.option(
    "--steps",
    "-s",
    default="all",
    help="Pipeline steps to run: all, ingest, transcribe, nlp, publish (comma-separated).",
)
@click.option("--dry-run", is_flag=True, help="Skip publishing (save outputs only).")
@click.option("--stt-method", default=None, help="Override STT method: api or local.")
@click.option("--language", default=None, help="Override language code (e.g., pt, en).")
@click.option("--keep-wav", is_flag=True, help="Keep the extracted .wav files.")
@click.pass_context
def process(ctx, input_source, steps, dry_run, stt_method, language, keep_wav):
    """Process a media file or URL through the automation pipeline.

    INPUT_SOURCE can be a YouTube URL, local file path, or RSS feed URL.
    """
    settings: Settings = ctx.obj["settings"]

    # Apply CLI overrides
    if stt_method:
        settings.stt.method = stt_method
    if language:
        settings.language = language
        settings.stt.language = language
    if keep_wav:
        settings.audio.keep_wav = True

    # Parse steps
    step_list = [s.strip() for s in steps.split(",")]
    run_all = "all" in step_list
    for s in step_list:
        if s not in VALID_STEPS:
            click.echo(f"❌ Invalid step: {s}. Valid: {', '.join(VALID_STEPS)}", err=True)
            sys.exit(1)

    start_time = time.time()
    report = {
        "input": input_source,
        "steps_run": [],
        "status": "started",
        "errors": [],
    }

    click.echo("🚀 Podcast/YouTube Automation Pipeline")
    click.echo(f"   Input: {input_source}")
    click.echo(f"   Steps: {steps}")
    click.echo(f"   Language: {settings.language}")
    click.echo(f"   STT: {settings.stt.method} ({settings.stt.api_model})")
    click.echo(f"   LLM: {settings.llm.provider} ({settings.llm.model})")
    click.echo("")

    media_info = None
    audio_path = None
    segments = None
    summary = None
    chapters = None
    seo = None
    blog = None
    output_dir = None

    try:
        # ── Step 1: Ingest ──
        if run_all or "ingest" in step_list:
            click.echo("📥 Step 1/4: Ingesting media...")
            from app.ingest.downloader import ingest

            media_info = ingest(input_source)
            output_dir = OUTPUTS_DIR / media_info.slug
            output_dir.mkdir(parents=True, exist_ok=True)

            # Save media metadata
            _save_json(output_dir / "media_info.json", {
                "title": media_info.title,
                "slug": media_info.slug,
                "source_url": media_info.source_url,
                "description": media_info.description,
                "upload_date": media_info.upload_date,
                "duration": media_info.duration,
                "original_filename": media_info.original_filename,
                "metadata": media_info.metadata,
            })

            report["slug"] = media_info.slug
            report["title"] = media_info.title
            report["steps_run"].append("ingest")
            click.echo(f"   ✅ Ingested: {media_info.title}")
            click.echo(f"   📁 Output: outputs/{media_info.slug}/")
            click.echo("")

        # ── Step 2: Transcribe ──
        if run_all or "transcribe" in step_list:
            click.echo("🎙️  Step 2/4: Transcribing audio...")

            if media_info is None:
                click.echo("   ⚠️  No media info. Run with --steps=ingest,transcribe", err=True)
                sys.exit(1)

            # Extract audio
            from app.media.audio import extract_audio, get_media_duration, normalize_loudness

            audio_path = output_dir / "audio.wav"
            extract_audio(media_info.file_path, audio_path, settings.audio.sample_rate, settings.audio.channels)

            if settings.audio.normalize_loudness:
                norm_path = output_dir / "audio_normalized.wav"
                normalize_loudness(audio_path, settings.audio.target_lufs, norm_path)
                audio_path = norm_path

            duration = get_media_duration(audio_path)
            report["duration_seconds"] = round(duration, 1)
            click.echo(f"   🎵 Audio extracted: {round(duration / 60, 1)} min")

            # Transcribe
            from app.stt import transcribe

            segments = transcribe(
                str(audio_path),
                method=settings.stt.method,
                model=settings.stt.api_model if settings.stt.method == "api" else settings.stt.local_model,
                language=settings.stt.language,
            )

            # Save transcript outputs
            from app.utils.timecodes import (
                format_transcript_json,
                format_transcript_srt,
                format_transcript_vtt,
            )

            if "srt" in settings.outputs.transcript:
                srt_content = format_transcript_srt(segments)
                (output_dir / "transcript.srt").write_text(srt_content, encoding="utf-8")

            if "vtt" in settings.outputs.transcript:
                vtt_content = format_transcript_vtt(segments)
                (output_dir / "transcript.vtt").write_text(vtt_content, encoding="utf-8")

            if "json" in settings.outputs.transcript:
                json_data = format_transcript_json(segments)
                _save_json(output_dir / "transcript.json", json_data)

            report["transcript_segments"] = len(segments)
            report["steps_run"].append("transcribe")
            click.echo(f"   ✅ Transcribed: {len(segments)} segments")

            # Cleanup WAV files if not needed
            if not settings.audio.keep_wav:
                for wav in output_dir.glob("*.wav"):
                    wav.unlink()
                    log.info("wav_removed", path=str(wav))
                click.echo("   🗑️  WAV files removed (keep_wav=false)")
            click.echo("")

        # ── Step 3: NLP ──
        if run_all or "nlp" in step_list:
            click.echo("🧠 Step 3/4: Generating content (NLP)...")

            if segments is None:
                click.echo("   ⚠️  No transcript. Run with --steps=ingest,transcribe,nlp", err=True)
                sys.exit(1)

            # Clean transcript
            from app.nlp.clean import clean_transcript

            segments = clean_transcript(
                segments,
                language=settings.language,
                name_corrections=settings.name_corrections or None,
            )

            title = media_info.title if media_info else "Untitled"
            source = media_info.source_url or "" if media_info else ""
            duration_val = report.get("duration_seconds", 0)

            # Initialize LLM telemetry accumulator
            llm_usage = {
                "provider": settings.llm.provider,
                "model": settings.llm.model,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
            }

            # Generate summary
            from app.nlp.summarize import generate_blog, generate_chapters, generate_seo, generate_summary

            click.echo("   📝 Generating summary...")
            summary = generate_summary(segments, title, source, settings, usage_accumulator=llm_usage)
            _save_json(output_dir / "summary.json", summary.raw)

            # Generate chapters
            click.echo("   📑 Generating chapters...")
            chapters = generate_chapters(segments, title, duration_val, settings, usage_accumulator=llm_usage)
            chapters_data = [
                {
                    "start_time": ch.start_time,
                    "title": ch.title,
                    "description": ch.description,
                    "keywords": ch.keywords,
                }
                for ch in chapters
            ]
            _save_json(output_dir / "chapters.json", chapters_data)

            # Generate SEO
            click.echo("   🔍 Generating SEO metadata...")
            seo = generate_seo(segments, summary, title, settings, usage_accumulator=llm_usage)
            seo_data = {
                "titles": seo.titles,
                "description": seo.description,
                "tags": seo.tags,
                "hashtags": seo.hashtags,
            }
            _save_json(output_dir / "youtube.json", seo_data)

            # Generate blog post
            click.echo("   📰 Generating blog post...")
            blog = generate_blog(segments, summary, chapters, title, settings, usage_accumulator=llm_usage)
            (output_dir / "blog.md").write_text(blog, encoding="utf-8")

            # Generate show notes
            notes_md = _format_show_notes(title, summary, chapters, seo)
            (output_dir / "notes.md").write_text(notes_md, encoding="utf-8")

            report["llm_usage"] = llm_usage
            report["steps_run"].append("nlp")
            click.echo("   ✅ Content generated: summary, chapters, SEO, blog, notes")
            click.echo("")

        # ── Step 4: Publish ──
        if (run_all or "publish" in step_list) and not dry_run:
            click.echo("📤 Step 4/4: Publishing...")
            _run_publish(settings, output_dir, media_info, seo, chapters, blog, report)
            report["steps_run"].append("publish")
            click.echo("")
        elif dry_run:
            click.echo("⏭️  Step 4/4: Publishing skipped (--dry-run)")
            click.echo("")

        # ── Final Report ──
        elapsed = time.time() - start_time
        report["status"] = "completed"
        report["elapsed_seconds"] = round(elapsed, 1)
        report["elapsed_human"] = _format_elapsed(elapsed)

        if output_dir:
            _save_json(output_dir / "report.json", report)

        click.echo("=" * 50)
        click.echo("✅ Pipeline Complete!")
        click.echo(f"   ⏱️  Time: {report['elapsed_human']}")
        if output_dir:
            click.echo(f"   📁 Output: {output_dir}")
        click.echo(f"   Steps: {', '.join(report['steps_run'])}")
        click.echo("=" * 50)

    except Exception as e:
        elapsed = time.time() - start_time
        report["status"] = "failed"
        report["errors"].append(str(e))
        report["elapsed_seconds"] = round(elapsed, 1)

        if output_dir:
            _save_json(output_dir / "report.json", report)

        log.error("pipeline_failed", error=str(e), elapsed=round(elapsed, 1))
        click.echo(f"\n❌ Pipeline failed: {e}", err=True)
        sys.exit(1)


def _run_publish(settings, output_dir, media_info, seo, chapters, blog, report):
    """Run publishing integrations."""
    dest = settings.destinations

    if dest.youtube and seo:
        try:
            click.echo("   📺 YouTube: updating metadata...")
            from app.publish.youtube import update_video_from_outputs
            update_video_from_outputs(output_dir, settings)
            click.echo("   ✅ YouTube updated")
        except Exception as e:
            log.error("youtube_publish_failed", error=str(e))
            report["errors"].append(f"YouTube: {e}")
            click.echo(f"   ❌ YouTube failed: {e}")

    if dest.wordpress and blog:
        try:
            click.echo("   📝 WordPress: creating post...")
            from app.publish.wordpress import create_post_from_outputs
            create_post_from_outputs(output_dir, settings)
            click.echo("   ✅ WordPress post created")
        except Exception as e:
            log.error("wordpress_publish_failed", error=str(e))
            report["errors"].append(f"WordPress: {e}")
            click.echo(f"   ❌ WordPress failed: {e}")

    if dest.notion:
        try:
            click.echo("   📓 Notion: creating page...")
            from app.publish.notion import create_page_from_outputs
            create_page_from_outputs(output_dir, settings)
            click.echo("   ✅ Notion page created")
        except Exception as e:
            log.error("notion_publish_failed", error=str(e))
            report["errors"].append(f"Notion: {e}")
            click.echo(f"   ❌ Notion failed: {e}")

    if dest.notify_slack:
        try:
            from app.publish.notify import send_slack_notification
            send_slack_notification(output_dir, report)
            click.echo("   ✅ Slack notification sent")
        except Exception as e:
            log.error("slack_notify_failed", error=str(e))
            report["errors"].append(f"Slack: {e}")

    if dest.notify_email:
        try:
            from app.publish.notify import send_email_notification
            send_email_notification(output_dir, report)
            click.echo("   ✅ Email notification sent")
        except Exception as e:
            log.error("email_notify_failed", error=str(e))
            report["errors"].append(f"Email: {e}")


def _format_show_notes(title, summary, chapters, seo) -> str:
    """Format show notes as Markdown."""
    lines = [f"# {title}", ""]

    if summary:
        lines.append("## TL;DR")
        lines.append(summary.tldr)
        lines.append("")

        if summary.key_points:
            lines.append("## Key Points")
            for point in summary.key_points:
                lines.append(f"- {point}")
            lines.append("")

        if summary.quotes:
            lines.append("## Notable Quotes")
            for q in summary.quotes:
                text = q.get("text", q) if isinstance(q, dict) else q
                time_str = q.get("start_time", "") if isinstance(q, dict) else ""
                lines.append(f'> "{text}"')
                if time_str:
                    lines.append(f"> — *{time_str}*")
                lines.append("")

        if summary.resources:
            lines.append("## Resources Mentioned")
            for r in summary.resources:
                lines.append(f"- {r}")
            lines.append("")

    if chapters:
        lines.append("## Chapters")
        for ch in chapters:
            lines.append(f"- **{ch.start_time}** — {ch.title}")
            if ch.description:
                lines.append(f"  {ch.description}")
        lines.append("")

    if seo:
        if seo.tags:
            lines.append("## Tags")
            lines.append(", ".join(seo.tags))
            lines.append("")

        if seo.hashtags:
            lines.append("## Hashtags")
            lines.append(" ".join(seo.hashtags))
            lines.append("")

    return "\n".join(lines)


def _save_json(path: Path, data) -> None:
    """Save data as formatted JSON."""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _format_elapsed(seconds: float) -> str:
    """Format elapsed time as human-readable string."""
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes = int(seconds // 60)
    secs = int(seconds % 60)
    if minutes < 60:
        return f"{minutes}m {secs}s"
    hours = minutes // 60
    mins = minutes % 60
    return f"{hours}h {mins}m {secs}s"


if __name__ == "__main__":
    cli()
