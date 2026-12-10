"""Perceptual hashing shared by all media types."""

from __future__ import annotations

HASH_SIZE = 8  # dHash of 8x8 = 64 bits.


def dhash_from_gray(px: bytes, hash_size: int = HASH_SIZE) -> int:
    """Difference hash of a ``(hash_size + 1) x hash_size`` grayscale bitmap.

    ``px`` is row-major, one byte per pixel. Each bit says whether a pixel is
    brighter than its right neighbour, which survives resizing, re-encoding
    and small colour changes.
    """
    width = hash_size + 1
    if len(px) != width * hash_size:
        raise ValueError(f"expected {width * hash_size} pixels, got {len(px)}")
    value = 0
    for row in range(hash_size):
        base = row * width
        for col in range(hash_size):
            value = (value << 1) | (px[base + col] > px[base + col + 1])
    return value


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()
