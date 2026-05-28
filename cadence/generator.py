"""Core generation logic.

The Generator class is the public entry point. It:
1. Distributes posts across pillars by weight
2. Builds prompts per post via cadence.prompts
3. Calls the LLM (Anthropic by default) or returns mock data
4. Parses and validates the structured JSON response
5. Tracks recent posts in the batch so the model can avoid repetition

The LLM client is abstracted behind a small interface so swapping providers
or wiring a fake for tests is a 20-line change.
"""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import asdict, dataclass, field
from typing import Protocol

from pydantic import BaseModel, Field, ValidationError

from cadence.config import BrandVoice, Pillar
from cadence.platforms import Platform, get_platform
from cadence.prompts import build_messages

logger = logging.getLogger(__name__)


DEFAULT_MODEL = os.getenv("CADENCE_DEFAULT_MODEL", "claude-sonnet-4-5")


class GeneratedPostSchema(BaseModel):
    """The schema we expect back from the model. Validated before returning."""

    caption: str = Field(..., min_length=1)
    hashtags: list[str] = Field(default_factory=list)
    image_prompt: str = Field(..., min_length=1)
    pillar: str = Field(..., min_length=1)
    reasoning: str = Field(..., min_length=1)


@dataclass
class GeneratedPost:
    """A single generated post, with metadata for the human reviewer."""

    caption: str
    hashtags: list[str]
    image_prompt: str
    pillar: str
    reasoning: str
    platform: str
    client: str
    model: str
    is_mock: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------------
# LLM client abstraction
# ---------------------------------------------------------------------------


class LLMClient(Protocol):
    """Minimal protocol so we can mock or swap providers cleanly."""

    def complete(self, *, system: str, messages: list[dict], model: str) -> str: ...


class AnthropicClient:
    """Thin wrapper around the Anthropic Messages API."""

    def __init__(self, api_key: str | None = None) -> None:
        try:
            import anthropic  # type: ignore
        except ImportError as exc:  # pragma: no cover
            raise ImportError(
                "The 'anthropic' package is required. Install with `pip install anthropic`."
            ) from exc
        self._anthropic = anthropic
        key = api_key or os.getenv("ANTHROPIC_API_KEY")
        if not key:
            raise RuntimeError(
                "ANTHROPIC_API_KEY not set. Either export it, put it in .env, "
                "or run with --mock for canned responses."
            )
        self._client = anthropic.Anthropic(api_key=key)

    def complete(self, *, system: str, messages: list[dict], model: str) -> str:
        response = self._client.messages.create(
            model=model,
            max_tokens=1024,
            system=system,
            messages=messages,
        )
        # Anthropic returns a list of content blocks; we want the text from the first one.
        text_parts = [
            block.text for block in response.content
            if getattr(block, "type", None) == "text"
        ]
        return "".join(text_parts).strip()


class MockClient:
    """Returns canned responses so the demo runs without an API key.

    Useful for the Streamlit demo and CI. Returns deterministic but visibly
    varied output across pillars so demo runs don't look broken.
    """

    # Cycles to vary output even for pillars we don't have canned content for
    _fallback_templates = [
        "A thing we've been working on lately at {client}: paying attention to the small "
        "stuff that usually goes unnoticed. Sometimes that's where the actual difference is.",
        "Quick one from the {client} team this week — when something feels like it's working, "
        "we try to stop and ask why. That's usually when we learn the most.",
        "Reminder for anyone keeping up with {client}: the cadence we've been on lately is "
        "deliberate, not accidental. More on what we're trying out soon.",
        "Something we've heard from a lot of you recently — and we wanted to say thanks. "
        "It's the kind of feedback that makes the work feel worth doing.",
    ]
    _call_count = 0

    def complete(self, *, system: str, messages: list[dict], model: str) -> str:
        user_text = messages[-1]["content"] if messages else ""
        pillar = _extract_marker(user_text, r"Pillar: (\w+)") or "general"
        platform = _extract_marker(user_text, r"## PLATFORM: ([\w\s().]+)") or "Instagram"
        client_name = _extract_marker(user_text, r"Name: (.+)") or "Sample Client"

        # Pillar-keyed canned content. Covers the common pillar names; falls
        # through to a rotating template for any other pillar.
        caption_by_pillar = {
            "educational": (
                f"Quick reminder for {client_name.split(' ')[0].lower()} families: "
                "the best time to check in on a habit isn't when something goes wrong — "
                "it's when everything feels fine. That's when small adjustments stick.\n\n"
                "What's one small thing you've been meaning to look at this month?"
            ),
            "team_spotlight": (
                "Meet someone behind the scenes here. Quiet about it, but the kind of "
                "person who makes everything else work. We're lucky to have her, and "
                "if you've worked with us, you've probably already noticed."
            ),
            "community": (
                "Spotted around town this week — and we wanted to say thanks to the "
                "folks who keep showing up for events that matter. Huntsville does this "
                "really well. We try not to take it for granted."
            ),
            "promotional": (
                "Quick note: our schedule for the next few weeks is filling up faster "
                "than usual. If you've been meaning to reach out, this is a good week "
                "for it. We'll make sure you get on the calendar."
            ),
            "coffee_education": (
                "two-second tip if you're brewing at home: weigh your coffee, not your water. "
                "most home setups underdose by 15-20%, which is why your pour-over tastes "
                "thin even when you 'followed the recipe.' a $12 kitchen scale fixes it."
            ),
            "new_arrivals": (
                "new on filter this week: a washed colombia from finca la esperanza, roasted "
                "light. we're getting black tea, white grape, and a little honey on the finish. "
                "if you usually go iced, this one's worth trying hot first."
            ),
            "huntsville_life": (
                "quick PSA for downtown folks: we're going to be slammed during First Friday so "
                "if you need your usual, hit us before 5. we'll be open till 8 with a limited menu."
            ),
            "behind_the_bar": (
                "roast day photos coming this week — we're cupping a new ethiopian lot and the "
                "natural process notes are wild. blueberry, candied strawberry, and finish like "
                "iced tea. probably on bar by friday."
            ),
            "impact_stories": (
                "Three years ago Marcus was matched with his mentor James. This summer he "
                "started his first job — at the shop James helped him apply to. Matches like "
                "this aren't magic. They're hours, showing up, every week, for years. Thank you, James."
            ),
            "gratitude": (
                "A quick thank you to the local businesses who funded this year's spring "
                "mentor training. Real dollars, real impact — 24 new mentors trained and "
                "matched because of those gifts."
            ),
            "program_education": (
                "Most-asked question we get from prospective mentors: \"Am I qualified to do "
                "this?\" The answer is almost always yes. We're looking for adults who can "
                "commit 4 hours a month for a year. We train you. You don't need a background "
                "in education or counseling."
            ),
            "calls_to_action": (
                "Mentor info night is next Tuesday at 6pm. Come learn what mentoring looks "
                "like, meet some of our current mentors, and ask anything. No pressure to "
                "sign up — just come see."
            ),
        }

        if pillar.lower() in caption_by_pillar:
            caption = caption_by_pillar[pillar.lower()]
        else:
            template = MockClient._fallback_templates[
                MockClient._call_count % len(MockClient._fallback_templates)
            ]
            caption = template.format(client=client_name)
        MockClient._call_count += 1

        canned = {
            "caption": caption,
            "hashtags": ["HuntsvilleAL", "MadisonCounty", "RocketCity"],
            "image_prompt": (
                f"A warm, naturally-lit photo relevant to {pillar} for {client_name}, "
                "in the brand's visual style."
            ),
            "pillar": pillar,
            "reasoning": (
                f"[MOCK OUTPUT] Generated by Cadence's mock client for demo purposes. "
                f"Real generation would call {model} with the constructed prompt."
            ),
        }
        return json.dumps(canned)


def _extract_marker(text: str, pattern: str) -> str | None:
    match = re.search(pattern, text)
    return match.group(1).strip() if match else None


@dataclass
class GenerationRequest:
    brand: BrandVoice
    platform: Platform
    count: int = 10
    model: str = DEFAULT_MODEL
    topic_hints: list[str] = field(default_factory=list)


class Generator:
    def __init__(self, client: LLMClient | None = None, mock: bool = False) -> None:
        if mock or os.getenv("CADENCE_MOCK") == "1":
            self.client: LLMClient = MockClient()
            self.is_mock = True
        else:
            self.client = client or AnthropicClient()
            self.is_mock = isinstance(self.client, MockClient)

    def generate(self, request: GenerationRequest) -> list[GeneratedPost]:
        posts: list[GeneratedPost] = []
        recent: list[str] = []
        for i in range(request.count):
            pillar = request.brand.pick_pillar(i, request.count)
            topic_hint = request.topic_hints[i] if i < len(request.topic_hints) else None
            post = self._generate_one(
                brand=request.brand, pillar=pillar, platform=request.platform,
                model=request.model, recent_posts=recent, topic_hint=topic_hint,
            )
            posts.append(post)
            recent.append(post.caption)
        return posts

    def _generate_one(self, *, brand, pillar, platform, model, recent_posts, topic_hint) -> GeneratedPost:
        system, messages = build_messages(
            brand=brand, pillar=pillar, platform=platform,
            recent_posts=recent_posts, topic_hint=topic_hint,
        )
        raw = self.client.complete(system=system, messages=messages, model=model)
        parsed = _parse_response(raw)
        return GeneratedPost(
            caption=parsed.caption, hashtags=parsed.hashtags,
            image_prompt=parsed.image_prompt, pillar=parsed.pillar or pillar.name,
            reasoning=parsed.reasoning, platform=platform.name,
            client=brand.client.name, model=model, is_mock=self.is_mock,
        )


def _parse_response(raw: str) -> GeneratedPostSchema:
    cleaned = raw.strip()
    fence_match = re.search(r"```(?:json)?\s*(.+?)\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    else:
        brace_match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if brace_match:
            cleaned = brace_match.group(0)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Model returned invalid JSON: {exc}\n---\n{raw[:500]}") from exc
    try:
        return GeneratedPostSchema.model_validate(data)
    except ValidationError as exc:
        raise ValueError(f"Model output failed schema validation: {exc}") from exc


def quick_generate(config_path: str, platform_name: str = "instagram", count: int = 10,
                   mock: bool = False, model: str | None = None) -> list[GeneratedPost]:
    from cadence.config import load_config
    brand = load_config(config_path)
    platform = get_platform(platform_name)
    generator = Generator(mock=mock)
    request = GenerationRequest(brand=brand, platform=platform, count=count, model=model or DEFAULT_MODEL)
    return generator.generate(request)
