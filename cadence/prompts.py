"""Prompt construction for Cadence.

The product is the prompt. Everything else is plumbing.

A few choices worth knowing:

1. The system prompt is voice-agnostic — it tells the model what its job is.
   The user prompt carries the brand voice. This means the system prompt is
   cacheable across calls (cheaper, faster) while the user prompt varies per post.

2. Reference posts go in the user prompt with explicit "voice anchors, do not
   copy" framing. Without this framing, the model tends to lift phrases verbatim.

3. Compliance constraints are restated near the end of the prompt (recency bias)
   and reinforced in the JSON schema description.

4. Recent posts (to avoid repetition) are listed as titles/openers rather than
   full text, to keep the prompt focused and short.
"""
from __future__ import annotations

import json
from textwrap import dedent

from cadence.config import BrandVoice, Pillar
from cadence.platforms import Platform


SYSTEM_PROMPT = dedent(
    """
    You are a senior social media copywriter at a small marketing agency.
    Your job is to draft a single social media post that sounds unmistakably
    like a specific client — not like generic marketing copy and not like an AI.

    Your output is always:
    - One post (not a series, not options)
    - Returned as valid JSON matching the schema provided
    - Faithful to the brand voice configuration, including all do's and don'ts
    - Appropriate for the platform's format and conventions
    - Free of any banned topics

    You write drafts that a human editor will review and approve. Aim for
    "good first draft" — close enough that a 30-second edit ships it.
    """
).strip()


OUTPUT_SCHEMA = {
    "type": "object",
    "required": ["caption", "hashtags", "image_prompt", "pillar", "reasoning"],
    "properties": {
        "caption": {
            "type": "string",
            "description": "The post text, in the brand voice, following all do's/don'ts.",
        },
        "hashtags": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Hashtags WITHOUT the # symbol. Number depends on platform.",
        },
        "image_prompt": {
            "type": "string",
            "description": "One sentence describing the ideal accompanying image.",
        },
        "pillar": {
            "type": "string",
            "description": "The content pillar this post addresses.",
        },
        "reasoning": {
            "type": "string",
            "description": (
                "1-2 sentences explaining how this post fits the brand voice. "
                "For the human reviewer, not for publication."
            ),
        },
    },
}


def _format_list(items: list[str], bullet: str = "- ") -> str:
    if not items:
        return "(none)"
    return "\n".join(f"{bullet}{item}" for item in items)


def _format_reference_posts(posts: list[str]) -> str:
    if not posts:
        return "(no reference posts provided — rely on the voice attributes and do/don't rules)"
    lines = []
    for i, post in enumerate(posts, 1):
        snippet = post.strip()
        lines.append(f'  [{i}] "{snippet}"')
    return "\n".join(lines)


def _format_recent_posts(posts: list[str]) -> str:
    if not posts:
        return "(none — this is the first post in the batch)"
    lines = []
    for post in posts:
        opener = post.strip().split("\n")[0][:120]
        lines.append(f"  - {opener}...")
    return "\n".join(lines)


def build_user_prompt(
    brand: BrandVoice,
    pillar: Pillar,
    platform: Platform,
    recent_posts: list[str] | None = None,
    topic_hint: str | None = None,
) -> str:
    """Construct the user prompt for one post generation."""
    recent_posts = recent_posts or []

    location_line = f"Location: {brand.client.location}" if brand.client.location else ""

    sections = [
        "## CLIENT",
        f"Name: {brand.client.name}",
        f"Industry: {brand.client.industry}",
        location_line,
        "",
        "## VOICE",
        f"Tone attributes: {', '.join(brand.voice.attributes)}",
        "",
        "Do:",
        _format_list(brand.voice.do),
        "",
        "Don't:",
        _format_list(brand.voice.dont),
        "",
        "## AUDIENCE",
        f"Primary: {brand.audience.primary}",
    ]
    if brand.audience.secondary:
        sections.append(f"Secondary: {brand.audience.secondary}")

    sections += [
        "",
        "## CONTENT PILLAR FOR THIS POST",
        f"Pillar: {pillar.name}",
        f"Description: {pillar.description}",
    ]
    if pillar.examples:
        sections += ["", "Example topics within this pillar:", _format_list(pillar.examples)]

    sections += [
        "",
        f"## PLATFORM: {platform.name}",
        platform.length_guidance,
        platform.hashtag_guidance,
        f"Voice notes: {platform.voice_notes}",
        "",
        "## REFERENCE POSTS (use as voice anchors, do NOT copy phrasing verbatim)",
        _format_reference_posts(brand.reference_posts),
        "",
        "## RECENT POSTS IN THIS BATCH (do not duplicate topics or openings)",
        _format_recent_posts(recent_posts),
        "",
        "## COMPLIANCE",
        f"Banned topics: {', '.join(brand.compliance.banned_topics) or '(none)'}",
    ]
    if brand.compliance.required_disclosures:
        sections += [
            "Required disclosures (include verbatim if relevant):",
            _format_list(brand.compliance.required_disclosures),
        ]

    if topic_hint:
        sections += ["", "## OPTIONAL TOPIC HINT FROM THE TEAM", topic_hint]

    sections += [
        "",
        "## TASK",
        f"Write one {platform.name} post for {brand.client.name} in the {pillar.name} pillar.",
        "It must sound like the brand, follow every voice rule, fit the platform format,",
        "avoid all banned topics, and not duplicate any recent post.",
        "",
        "## OUTPUT",
        "Return a single JSON object matching this schema. Return ONLY the JSON, no preamble.",
        "```json",
        json.dumps(OUTPUT_SCHEMA, indent=2),
        "```",
    ]

    # Filter out empty lines created by optional fields
    return "\n".join(s for s in sections if s != "")


def build_messages(
    brand: BrandVoice,
    pillar: Pillar,
    platform: Platform,
    recent_posts: list[str] | None = None,
    topic_hint: str | None = None,
) -> tuple[str, list[dict]]:
    """Build (system_prompt, messages) tuple ready for the Anthropic SDK."""
    user_prompt = build_user_prompt(
        brand=brand,
        pillar=pillar,
        platform=platform,
        recent_posts=recent_posts,
        topic_hint=topic_hint,
    )
    messages = [{"role": "user", "content": user_prompt}]
    return SYSTEM_PROMPT, messages
