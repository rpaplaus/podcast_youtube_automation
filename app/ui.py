"""Gradio Web UI for Podcast/YouTube Automation."""

import os
import subprocess
import json
from pathlib import Path

import gradio as gr

from app.config import OUTPUTS_DIR

# Ensure outputs dir exists
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)


def get_available_runs() -> list[str]:
    """Get list of completed run directories in outputs/."""
    if not OUTPUTS_DIR.exists():
        return []
    runs = [d.name for d in OUTPUTS_DIR.iterdir() if d.is_dir() and d.name != "tmp"]
    return sorted(runs, reverse=True)


def run_pipeline(
    url_input: str,
    file_input: str | None,
    steps: list[str],
    dry_run: bool,
    keep_wav: bool,
):
    """Run the CLI pipeline as a subprocess and stream output."""
    if not url_input and not file_input:
        yield "❌ Error: Please provide a YouTube URL or upload a local file."
        return

    # File input takes precedence if both are somehow provided, but usually one is empty
    input_source = file_input if file_input else url_input

    cmd = ["python", "-m", "app.main", "process", input_source]

    # Handle steps
    if not steps:
        yield "❌ Error: Please select at least one step to run."
        return

    # If all 4 are selected, we can just say 'all'
    if len(steps) == 4:
        cmd.extend(["--steps", "all"])
    else:
        cmd.extend(["--steps", ",".join(steps)])

    if dry_run:
        cmd.append("--dry-run")

    if keep_wav:
        cmd.append("--keep-wav")

    yield f"🚀 Starting pipeline...\nCommand: {' '.join(cmd)}\n\n"

    # Run process and yield output line by line
    env = os.environ.copy()
    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env=env,
    )

    full_output = f"🚀 Starting pipeline...\nCommand: {' '.join(cmd)}\n\n"
    if process.stdout:
        for line in iter(process.stdout.readline, ""):
            full_output += line
            yield full_output

    process.stdout.close()
    return_code = process.wait()

    if return_code == 0:
        full_output += "\n✅ Pipeline finished successfully!"
    else:
        full_output += f"\n❌ Pipeline failed with exit code {return_code}."
    
    yield full_output


def load_run_data(run_name: str):
    """Load files from a specific run directory to display in the UI."""
    if not run_name:
        return None, "", "{}", "{}", "", ""

    run_dir = OUTPUTS_DIR / run_name
    if not run_dir.exists():
        return None, "", "{}", "{}", "", ""

    # Gather all files for the download component
    download_files = [str(f) for f in run_dir.iterdir() if f.is_file()]

    # Helper to read file safely
    def read_file(filename: str, default: str = "") -> str:
        filepath = run_dir / filename
        if filepath.exists():
            return filepath.read_text(encoding="utf-8")
        return default

    # Read specific outputs for visualization
    srt_content = read_file("transcript.srt", "No SRT transcript found.")
    
    # JSON files
    summary_content = read_file("summary.json", "{}")
    try:
        # validate json format for the gr.JSON component
        summary_json = json.loads(summary_content)
    except:
        summary_json = {"error": "Invalid summary.json or not found"}

    youtube_content = read_file("youtube.json", "{}")
    try:
        youtube_json = json.loads(youtube_content)
    except:
        youtube_json = {"error": "Invalid youtube.json or not found"}

    # Markdown files
    blog_content = read_file("blog.md", "_No blog post found._")
    notes_content = read_file("notes.md", "_No show notes found._")

    return download_files, srt_content, summary_json, youtube_json, blog_content, notes_content


# ─── UI Layout ───

with gr.Blocks(title="Podcast/YouTube Automation", theme=gr.themes.Base()) as demo:
    gr.Markdown("# 🎙️ Podcast/YouTube Automation Pipeline")

    with gr.Tabs():
        # --- TAB 1: RUN PIPELINE ---
        with gr.Tab("🚀 Run Pipeline"):
            with gr.Row():
                with gr.Column(scale=1):
                    gr.Markdown("### 1. Input Media")
                    url_input = gr.Textbox(
                        label="YouTube URL or RSS Link",
                        placeholder="https://www.youtube.com/watch?v=...",
                    )
                    file_input = gr.File(
                        label="Or Upload Local File",
                        file_types=["audio", "video"],
                        type="filepath",
                    )

                with gr.Column(scale=1):
                    gr.Markdown("### 2. Pipeline Settings")
                    steps_checkbox = gr.CheckboxGroup(
                        choices=["ingest", "transcribe", "nlp", "publish"],
                        value=["ingest", "transcribe", "nlp", "publish"],
                        label="Steps to Run",
                    )
                    dry_run_checkbox = gr.Checkbox(
                        label="Skip Publishing (Dry Run)",
                        value=False,
                    )
                    keep_wav_checkbox = gr.Checkbox(
                        label="Keep .WAV File",
                        value=False,
                        info="Useful for debugging or manual editing.",
                    )

                    run_btn = gr.Button("🚀 Start Processing", variant="primary")

            with gr.Row():
                output_log = gr.TextArea(
                    label="Terminal Output",
                    lines=15,
                    max_lines=30,
                    interactive=False,
                )

            # Event wiring
            run_btn.click(
                fn=run_pipeline,
                inputs=[url_input, file_input, steps_checkbox, dry_run_checkbox, keep_wav_checkbox],
                outputs=output_log,
            )

        # --- TAB 2: VIEW OUTPUTS ---
        with gr.Tab("📂 View Outputs"):
            with gr.Row():
                run_dropdown = gr.Dropdown(
                    choices=get_available_runs(),
                    label="Select a previous run",
                    interactive=True,
                )
                refresh_btn = gr.Button("🔄 Refresh Run List")

            with gr.Row():
                download_area = gr.File(
                    label="Download Output Files",
                    file_count="multiple",
                    interactive=False,
                )

            with gr.Tabs():
                with gr.Tab("Transcription (SRT)"):
                    srt_view = gr.TextArea(label="transcript.srt", lines=20, interactive=False)
                
                with gr.Tab("Metadata (JSON)"):
                    with gr.Row():
                        summary_view = gr.JSON(label="summary.json")
                        youtube_view = gr.JSON(label="youtube.json")
                
                with gr.Tab("Content (Markdown)"):
                    with gr.Row():
                        blog_view = gr.Markdown(label="blog.md")
                        notes_view = gr.Markdown(label="notes.md")

            # Event wiring
            def update_dropdown():
                return gr.Dropdown(choices=get_available_runs())

            refresh_btn.click(
                fn=update_dropdown,
                inputs=None,
                outputs=run_dropdown,
            )

            run_dropdown.change(
                fn=load_run_data,
                inputs=run_dropdown,
                outputs=[
                    download_area,
                    srt_view,
                    summary_view,
                    youtube_view,
                    blog_view,
                    notes_view,
                ],
            )

if __name__ == "__main__":
    # Launch the Gradio app
    demo.queue().launch(server_name="0.0.0.0", server_port=7860, share=False)
