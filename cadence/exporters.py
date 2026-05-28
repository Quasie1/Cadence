"""Exporters for generated posts.

CSV is the format most scheduling tools (Later, Buffer, Hootsuite) accept.
JSON is for programmatic downstream consumption.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable

from cadence.generator import GeneratedPost


CSV_FIELDS = [
    "client",
    "platform",
    "pillar",
    "caption",
    "hashtags",
    "image_prompt",
    "reasoning",
    "model",
    "is_mock",
]


def to_csv(posts: Iterable[GeneratedPost], path: str | Path) -> Path:
    """Write posts to a CSV file. Returns the resolved path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        for post in posts:
            row = post.to_dict()
            row["hashtags"] = " ".join(f"#{tag}" for tag in row["hashtags"])
            writer.writerow({k: row.get(k, "") for k in CSV_FIELDS})
    return path


def to_json(posts: Iterable[GeneratedPost], path: str | Path) -> Path:
    """Write posts to a JSON file. Returns the resolved path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = [post.to_dict() for post in posts]
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    return path
