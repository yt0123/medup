"""Duplicate detection for videos.

Two modes:

* Exact (default): byte-identical files by SHA-256. Only files that share
  their size with another video are hashed, since a file with a unique size
  cannot have an identical copy. Needs nothing beyond Python.
* Sampled (``threshold > 0``): near duplicates by frames sampled with
  ffmpeg; see ``medup.video.sampling``. Needs ffmpeg and ffprobe.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from ..dedup import DuplicateGroup, group_duplicates
from ..media import MediaFile, analyze_file
from . import sampling
from .sampling import DEFAULT_SAMPLES, VideoInfo, missing_tools

# ".ts" (MPEG transport stream) is left out: it clashes with TypeScript files.
EXTENSIONS = frozenset(
    {".mp4", ".m4v", ".mov", ".avi", ".mkv", ".webm", ".wmv", ".flv",
     ".mpg", ".mpeg", ".3gp", ".mts", ".m2ts"}
)

analyze = analyze_file


def analyze_sampled(path: Path, samples: int = DEFAULT_SAMPLES) -> VideoInfo:
    return sampling.analyze(path, samples)


def candidates(paths: Sequence[Path]) -> list[Path]:
    """Keep only files whose size matches at least one other file."""
    sizes = {p: p.stat().st_size for p in paths}
    counts = Counter(sizes.values())
    return [p for p in paths if counts[sizes[p]] > 1]


def find_duplicates(
    videos: Sequence[MediaFile], *, threshold: int = 0, keep: str = "best"
) -> list[DuplicateGroup[MediaFile]]:
    """Group duplicate videos.

    With ``threshold`` 0, only byte-identical files. Above 0, ``videos`` must
    come from ``analyze_sampled`` and ``threshold`` is the maximum mean
    frame distance (0-64).
    """
    if threshold < 0:
        raise ValueError("threshold must be >= 0")
    links = sampling.similar_pairs(videos, threshold) if threshold > 0 else ()
    return group_duplicates(videos, links=links, keep=keep)


__all__ = [
    "DEFAULT_SAMPLES", "EXTENSIONS", "VideoInfo", "analyze", "analyze_sampled",
    "candidates", "find_duplicates", "missing_tools",
]
