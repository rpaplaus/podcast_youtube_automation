"""LLM prompt templates for content generation."""

from __future__ import annotations

# ─── System Prompt ───

SYSTEM_PROMPT = """You are an editorial assistant specialized in podcasts and YouTube content.
Your job is to produce accurate, concise, and SEO-friendly outputs.

Rules:
- NEVER invent facts. Use ONLY information from the provided transcript.
- Maintain the tone and style specified by the user.
- When quoting, use exact text from the transcript.
- Always respond in the language specified by the user (default: {language}).
- Format output strictly as requested (JSON, Markdown, etc.)."""


# ─── Summarize Prompt ───

SUMMARIZE_PROMPT = """Analyze the following podcast/video transcript and produce a structured summary.

Title: {title}
Source: {source}
Language: {language}

Transcript:
---
{transcript_text}
---

Produce a JSON response with this exact structure:
{{
  "tldr": "A concise 2-3 sentence summary of the entire content",
  "key_points": [
    "Key point 1",
    "Key point 2",
    "Key point 3 (up to 10 max)"
  ],
  "quotes": [
    {{
      "text": "Exact quote from transcript",
      "start_time": "mm:ss"
    }}
  ],
  "resources": [
    "Any tools, books, websites, or resources mentioned"
  ]
}}

Include 3-5 of the most impactful quotes. List all resources/tools/books mentioned."""


# ─── Chapters Prompt ───

CHAPTERS_PROMPT = """Generate YouTube-style chapters from this podcast/video transcript.

Title: {title}
Total Duration: {duration}
Language: {language}

Transcript with timestamps:
---
{transcript_with_timestamps}
---

Produce a JSON array of chapters:
[
  {{
    "start_time": "0:00",
    "title": "Chapter title (max 60 characters)",
    "description": "Brief 1-sentence description",
    "keywords": ["keyword1", "keyword2"]
  }}
]

Rules:
- First chapter MUST start at 0:00
- Titles must be <= 60 characters
- Include 5-15 chapters depending on content length
- Chapters must be chronologically ordered
- Each chapter should represent a distinct topic shift"""


# ─── SEO Prompt ───

SEO_PROMPT = """Generate SEO-optimized metadata for this podcast/video content.

Title: {title}
Summary: {summary}
Language: {language}
Tone: {tone}
Target Keywords: {target_keywords}

Transcript excerpt:
---
{transcript_excerpt}
---

Produce a JSON response:
{{
  "titles": [
    "Title option 1 (<= 70 chars, keyword-focused)",
    "Title option 2",
    "... (generate {num_titles} options)"
  ],
  "description": "2-3 paragraph YouTube/podcast description.\\n\\nInclude main topics, value proposition, and call to action.\\n\\n--- Chapters ---\\n(chapters will be inserted here)\\n\\n--- Links ---\\n[Placeholder for relevant links]",
  "tags": [
    "tag1", "tag2", "... ({num_tags} tags total)"
  ],
  "hashtags": [
    "#hashtag1", "#hashtag2", "... ({num_hashtags} hashtags total)"
  ]
}}

Rules:
- Titles should include the main keyword naturally
- Description must be engaging and informative (not clickbait)
- Tags should mix broad and specific keywords
- Include the target keywords in tags"""


# ─── Blog Post Prompt ───

BLOG_PROMPT = """Write a blog post based on this podcast/video transcript.

Title: {title}
Summary: {summary}
Chapters: {chapters}
Language: {language}
Tone: {tone}

Transcript:
---
{transcript_text}
---

Write a blog post in Markdown format (800-1200 words):

## Structure:
1. **Introduction** — Hook the reader, introduce the topic
2. **Main sections** (H2 headings) — One per major topic from the chapters
3. **Key subsections** (H3 headings) — Detail within each section
4. **Quotes** — Include 1-2 direct quotes from the transcript as blockquotes
5. **Bullet points** — Use for lists of tips, resources, takeaways
6. **Conclusion** — Summarize key takeaways with a CTA

Rules:
- Use ONLY facts from the transcript
- Include relevant quotes as Markdown blockquotes (> )
- Use H2 (##) for main sections and H3 (###) for subsections
- End with a clear call-to-action
- Target 800-1200 words
- Make it engaging and scannable"""


# ─── Social Media Prompt ───

SOCIAL_PROMPT = """Create social media posts for this podcast/video content.

Title: {title}
Summary: {summary}
Language: {language}
Hashtags: {hashtags}

Produce a JSON response:
{{
  "twitter": "Tweet text (max 280 chars) with key insight and hashtags",
  "linkedin": "LinkedIn post (200-300 words) with professional insight and engagement question",
  "instagram": "Instagram caption with emoji, value-driven hook, and hashtags"
}}"""
