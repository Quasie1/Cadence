"""Cadence — a brand-voice-aware social content generator for small marketing agencies."""

__version__ = "0.1.0"

from cadence.config import BrandVoice, load_config
from cadence.generator import Generator, GeneratedPost

__all__ = ["BrandVoice", "load_config", "Generator", "GeneratedPost", "__version__"]
