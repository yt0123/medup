"""Duplicate detection for images: exact copies and visually similar ones."""

from __future__ import annotations

from collections.abc import Sequence

from ..dedup import DuplicateGroup, group_duplicates
from .hashing import ImageInfo, analyze
from .similar import similar_pairs

EXTENSIONS = frozenset(
    {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tif", ".tiff", ".webp", ".heic", ".heif"}
)


def find_duplicates(
    images: Sequence[ImageInfo], *, threshold: int = 0, keep: str = "best"
) -> list[DuplicateGroup[ImageInfo]]:
    """Group duplicate images.

    ``threshold`` is the maximum Hamming distance between perceptual hashes.
    0 matches only byte-identical files.
    """
    if threshold < 0:
        raise ValueError("threshold must be >= 0")
    links = similar_pairs([i.dhash for i in images], threshold) if threshold > 0 else ()
    return group_duplicates(images, links=links, keep=keep)


__all__ = ["EXTENSIONS", "ImageInfo", "analyze", "find_duplicates"]
