"""Duplicate detection for videos: byte-identical copies only.

Video files are large, so only files that share their size with another
video are hashed: a file with a unique size cannot have an identical copy.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from ..dedup import DuplicateGroup, group_duplicates
from ..media import MediaFile, analyze_file

# ".ts" (MPEG transport stream) is left out: it clashes with TypeScript files.
EXTENSIONS = frozenset(
    {".mp4", ".m4v", ".mov", ".avi", ".mkv", ".webm", ".wmv", ".flv",
     ".mpg", ".mpeg", ".3gp", ".mts", ".m2ts"}
)

analyze = analyze_file


def candidates(paths: Sequence[Path]) -> list[Path]:
    """Keep only files whose size matches at least one other file."""
    sizes = {p: p.stat().st_size for p in paths}
    counts = Counter(sizes.values())
    return [p for p in paths if counts[sizes[p]] > 1]


def find_duplicates(
    videos: Sequence[MediaFile], *, keep: str = "best"
) -> list[DuplicateGroup[MediaFile]]:
    return group_duplicates(videos, keep=keep)


__all__ = ["EXTENSIONS", "analyze", "candidates", "find_duplicates"]
