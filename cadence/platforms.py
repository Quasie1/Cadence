"""Per-platform constraints and voice guidance.

Each platform has different expectations around length, hashtag usage, and tone.
The model is given platform-specific guidance as part of every generation request
so the output is platform-native, not just "social media copy."
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Platform:
    """Constraints and voice notes for a single social platform."""

    name: str
    caption_min_chars: int
    caption_max_chars: int
    target_chars: int  # the sweet-spot length we ask the model to aim for
    hashtag_min: int
    hashtag_max: int
    voice_notes: str

    @property
    def hashtag_guidance(self) -> str:
        if self.hashtag_max == 0:
            return "Do not include hashtags."
        return f"Suggest {self.hashtag_min}-{self.hashtag_max} relevant hashtags."

    @property
    def length_guidance(self) -> str:
        return (
            f"Caption length: between {self.caption_min_chars} and "
            f"{self.caption_max_chars} characters. Aim for roughly "
            f"{self.target_chars}."
        )


PLATFORMS: dict[str, Platform] = {
    "instagram": Platform(
        name="Instagram",
        caption_min_chars=80,
        caption_max_chars=2200,
        target_chars=400,
        hashtag_min=3,
        hashtag_max=8,
        voice_notes=(
            "Conversational, visual-first. Open with a hook in the first 1-2 "
            "lines (Instagram truncates after ~125 chars). Emojis are fine but "
            "sparingly — let the words carry. Calls-to-action work better as "
            "questions than commands."
        ),
    ),
    "linkedin": Platform(
        name="LinkedIn",
        caption_min_chars=150,
        caption_max_chars=3000,
        target_chars=900,
        hashtag_min=2,
        hashtag_max=4,
        voice_notes=(
            "Professional but human. Avoid corporate-speak and humblebragging. "
            "Stories and specific examples outperform abstract takes. Short "
            "paragraphs (1-3 sentences) read better than walls of text. "
            "Hashtags go at the end, not inline."
        ),
    ),
    "facebook": Platform(
        name="Facebook",
        caption_min_chars=40,
        caption_max_chars=63206,
        target_chars=250,
        hashtag_min=0,
        hashtag_max=3,
        voice_notes=(
            "Community-first, conversational. Local references, named people, "
            "and event mentions perform well. Hashtags are de-emphasized on "
            "Facebook — use sparingly or skip."
        ),
    ),
    "x": Platform(
        name="X (Twitter)",
        caption_min_chars=30,
        caption_max_chars=280,
        target_chars=220,
        hashtag_min=0,
        hashtag_max=2,
        voice_notes=(
            "Punchy and concise. Lead with the point. Threads should be "
            "explicit (single posts here). One or two hashtags max — too many "
            "reads as spam."
        ),
    ),
    "threads": Platform(
        name="Threads",
        caption_min_chars=40,
        caption_max_chars=500,
        target_chars=300,
        hashtag_min=0,
        hashtag_max=2,
        voice_notes=(
            "Casual and direct, midway between Instagram and X. Hashtags "
            "exist but are rarely used. Personality wins."
        ),
    ),
}


def get_platform(name: str) -> Platform:
    """Look up a platform by case-insensitive name."""
    key = name.strip().lower()
    if key not in PLATFORMS:
        available = ", ".join(sorted(PLATFORMS.keys()))
        raise ValueError(f"Unknown platform '{name}'. Available: {available}")
    return PLATFORMS[key]


def available_platforms() -> list[str]:
    """List supported platform keys."""
    return sorted(PLATFORMS.keys())
