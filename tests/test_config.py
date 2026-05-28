"""Tests for the config schema."""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from cadence.config import BrandVoice, load_config


SAMPLE_CONFIG = {
    "client": {"name": "Test Client", "industry": "testing"},
    "voice": {
        "attributes": ["clear", "honest"],
        "do": ["Be specific"],
        "dont": ["Be vague"],
    },
    "audience": {"primary": "Testers"},
    "pillars": [
        {"name": "a", "weight": 0.5, "description": "Pillar A"},
        {"name": "b", "weight": 0.5, "description": "Pillar B"},
    ],
}


def test_load_valid_config(tmp_path: Path) -> None:
    path = tmp_path / "valid.yaml"
    path.write_text(yaml.safe_dump(SAMPLE_CONFIG))
    brand = load_config(path)
    assert brand.client.name == "Test Client"
    assert len(brand.pillars) == 2


def test_pillar_weights_must_sum_to_one() -> None:
    bad = dict(SAMPLE_CONFIG)
    bad = {**SAMPLE_CONFIG}
    bad["pillars"] = [
        {"name": "a", "weight": 0.3, "description": "A"},
        {"name": "b", "weight": 0.3, "description": "B"},
    ]
    with pytest.raises(ValueError, match="Pillar weights must sum to 1.0"):
        BrandVoice.model_validate(bad)


def test_pillar_names_must_be_unique() -> None:
    bad = {**SAMPLE_CONFIG}
    bad["pillars"] = [
        {"name": "same", "weight": 0.5, "description": "A"},
        {"name": "same", "weight": 0.5, "description": "B"},
    ]
    with pytest.raises(ValueError, match="unique"):
        BrandVoice.model_validate(bad)


def test_voice_attributes_required() -> None:
    bad = {**SAMPLE_CONFIG}
    bad["voice"] = {"attributes": []}
    with pytest.raises(Exception):  # pydantic validation error
        BrandVoice.model_validate(bad)


def test_voice_attributes_dedupe() -> None:
    config = {**SAMPLE_CONFIG}
    config["voice"] = {
        "attributes": ["Warm", "warm", "Reassuring"],
        "do": [],
        "dont": [],
    }
    brand = BrandVoice.model_validate(config)
    assert len(brand.voice.attributes) == 2


def test_pillar_distribution_over_batch() -> None:
    """Pillar weights should determine batch distribution."""
    config = {**SAMPLE_CONFIG}
    config["pillars"] = [
        {"name": "big", "weight": 0.8, "description": "big"},
        {"name": "small", "weight": 0.2, "description": "small"},
    ]
    brand = BrandVoice.model_validate(config)
    picks = [brand.pick_pillar(i, 10).name for i in range(10)]
    big_count = picks.count("big")
    small_count = picks.count("small")
    # 8 big, 2 small expected (within tolerance of midpoint rounding)
    assert big_count == 8
    assert small_count == 2


def test_missing_file_raises() -> None:
    with pytest.raises(FileNotFoundError):
        load_config("does-not-exist.yaml")


def test_bundled_configs_all_validate() -> None:
    """The shipped example configs must always validate."""
    configs_dir = Path(__file__).parent.parent / "configs"
    yaml_files = list(configs_dir.glob("*.yaml"))
    assert yaml_files, "No example configs found"
    for path in yaml_files:
        brand = load_config(path)
        assert brand.client.name
        assert brand.pillars
