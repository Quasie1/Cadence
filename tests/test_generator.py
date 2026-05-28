"""Tests for the generator. Uses MockClient — no API calls."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from cadence.config import load_config
from cadence.generator import (
    GenerationRequest,
    Generator,
    MockClient,
    _parse_response,
)
from cadence.platforms import get_platform


CONFIGS_DIR = Path(__file__).parent.parent / "configs"


@pytest.fixture
def brand():
    return load_config(CONFIGS_DIR / "tvpd.yaml")


def test_generator_with_mock_client_returns_posts(brand) -> None:
    gen = Generator(mock=True)
    request = GenerationRequest(
        brand=brand,
        platform=get_platform("instagram"),
        count=5,
    )
    posts = gen.generate(request)
    assert len(posts) == 5
    for post in posts:
        assert post.caption
        assert post.image_prompt
        assert post.platform == "Instagram"
        assert post.client == brand.client.name
        assert post.is_mock is True


def test_pillar_distribution_in_batch(brand) -> None:
    """A batch of 20 should roughly match the pillar weight distribution."""
    gen = Generator(mock=True)
    request = GenerationRequest(
        brand=brand,
        platform=get_platform("instagram"),
        count=20,
    )
    posts = gen.generate(request)
    pillar_counts = {p.pillar.lower(): 0 for p in posts}
    for post in posts:
        pillar_counts[post.pillar.lower()] += 1
    # tvpd has educational=0.40, team_spotlight=0.25, community=0.20, promotional=0.15
    assert pillar_counts["educational"] == 8
    assert pillar_counts["team_spotlight"] == 5
    assert pillar_counts["community"] == 4
    assert pillar_counts["promotional"] == 3


def test_parse_response_clean_json() -> None:
    raw = json.dumps({
        "caption": "hello",
        "hashtags": ["a", "b"],
        "image_prompt": "an image",
        "pillar": "educational",
        "reasoning": "because",
    })
    parsed = _parse_response(raw)
    assert parsed.caption == "hello"


def test_parse_response_fenced_json() -> None:
    raw = """Sure, here is the post:

```json
{
  "caption": "hello",
  "hashtags": ["a"],
  "image_prompt": "an image",
  "pillar": "educational",
  "reasoning": "because"
}
```
"""
    parsed = _parse_response(raw)
    assert parsed.caption == "hello"


def test_parse_response_with_preamble() -> None:
    raw = """Here you go:

{
  "caption": "hello",
  "hashtags": ["a"],
  "image_prompt": "an image",
  "pillar": "educational",
  "reasoning": "because"
}
"""
    parsed = _parse_response(raw)
    assert parsed.caption == "hello"


def test_parse_response_invalid_json_raises() -> None:
    with pytest.raises(ValueError, match="invalid JSON"):
        _parse_response("not json at all")


def test_parse_response_missing_field_raises() -> None:
    raw = json.dumps({"caption": "hello"})  # missing required fields
    with pytest.raises(ValueError, match="schema validation"):
        _parse_response(raw)


def test_mock_client_returns_valid_schema() -> None:
    """Sanity: the MockClient output should pass our schema parser."""
    client = MockClient()
    raw = client.complete(
        system="x",
        messages=[{"role": "user", "content": "Pillar: educational\n## PLATFORM: Instagram\nName: Test Co"}],
        model="claude-sonnet-4-5",
    )
    parsed = _parse_response(raw)
    assert parsed.caption
    assert parsed.pillar == "educational"
