"""Brand voice configuration schema and loader.

The whole product hinges on this schema. A config that's too loose produces generic
output; a config that's too rigid produces brittle output. The trade-offs here are
deliberate.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator


class Client(BaseModel):
    """Basic identification for the client this config represents."""

    name: str = Field(..., min_length=1)
    industry: str = Field(..., min_length=1)
    location: str | None = None
    website: str | None = None


class Voice(BaseModel):
    """The actual voice fingerprint — tone attributes and explicit rules."""

    attributes: list[str] = Field(
        ...,
        min_length=1,
        description="Adjectives describing the voice (e.g. ['warm', 'reassuring']).",
    )
    do: list[str] = Field(
        default_factory=list,
        description="Voice rules expressed as positive instructions.",
    )
    dont: list[str] = Field(
        default_factory=list,
        description="Voice rules expressed as prohibitions.",
    )

    @field_validator("attributes", "do", "dont")
    @classmethod
    def _strip_and_dedupe(cls, items: list[str]) -> list[str]:
        seen: set[str] = set()
        result: list[str] = []
        for item in items:
            cleaned = item.strip()
            if cleaned and cleaned.lower() not in seen:
                seen.add(cleaned.lower())
                result.append(cleaned)
        return result


class Audience(BaseModel):
    """Who the content is for. Both primary and secondary are useful for the model."""

    primary: str = Field(..., min_length=1)
    secondary: str | None = None


class Pillar(BaseModel):
    """A content pillar — a recurring theme the brand publishes about.

    Weights across all pillars must sum to ~1.0. The generator uses weights to
    distribute content topics over a run (e.g. for 20 posts with educational=0.4,
    roughly 8 posts will be in the educational pillar).
    """

    name: str = Field(..., min_length=1)
    weight: float = Field(..., gt=0.0, le=1.0)
    description: str = Field(..., min_length=1)
    examples: list[str] = Field(default_factory=list)


class Compliance(BaseModel):
    """Compliance constraints — banned topics and required disclosures.

    Note: these are enforced via prompt, not post-hoc filtering. For regulated
    industries (healthcare, financial services), human review is non-optional.
    """

    banned_topics: list[str] = Field(default_factory=list)
    required_disclosures: list[str] = Field(default_factory=list)


class BrandVoice(BaseModel):
    """The full brand voice configuration for a single client."""

    client: Client
    voice: Voice
    audience: Audience
    pillars: list[Pillar] = Field(..., min_length=1)
    compliance: Compliance = Field(default_factory=Compliance)
    reference_posts: list[str] = Field(
        default_factory=list,
        description=(
            "Real posts written in the brand voice. Used as anchors during "
            "generation. More is better — aim for 5-15 examples."
        ),
    )

    @model_validator(mode="after")
    def _pillar_weights_sum_to_one(self) -> "BrandVoice":
        total = sum(p.weight for p in self.pillars)
        if not math.isclose(total, 1.0, abs_tol=0.01):
            raise ValueError(
                f"Pillar weights must sum to 1.0 (got {total:.3f}). "
                f"Pillars: {[(p.name, p.weight) for p in self.pillars]}"
            )
        names = [p.name for p in self.pillars]
        if len(names) != len(set(names)):
            raise ValueError(f"Pillar names must be unique. Got: {names}")
        return self

    def pick_pillar(self, index: int, total: int) -> Pillar:
        """Pick a pillar for the i-th post of a batch of N, distributed by weight.

        Deterministic so repeated runs are reproducible.
        """
        if total <= 0:
            raise ValueError("total must be positive")
        # Build cumulative weight ranges over the batch
        position = (index + 0.5) / total  # midpoint of slot i
        cumulative = 0.0
        for pillar in self.pillars:
            cumulative += pillar.weight
            if position <= cumulative:
                return pillar
        return self.pillars[-1]


def load_config(path: str | Path) -> BrandVoice:
    """Load and validate a brand voice config from a YAML file."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Brand voice config not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        raw: dict[str, Any] = yaml.safe_load(f)
    if not isinstance(raw, dict):
        raise ValueError(f"Config file {path} did not parse to a mapping.")
    return BrandVoice.model_validate(raw)


def list_configs(directory: str | Path = "configs") -> list[Path]:
    """List all .yaml configs in a directory."""
    directory = Path(directory)
    if not directory.exists():
        return []
    return sorted(directory.glob("*.yaml")) + sorted(directory.glob("*.yml"))
