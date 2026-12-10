"""Content and perceptual hashes for image files."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

try:  # Optional HEIC support.
    from pillow_heif import register_heif_opener  # type: ignore[import-not-found]

    register_heif_opener()
except ImportError:
    pass

HASH_SIZE = 8  # dHash of 8x8 = 64 bits.


@dataclass(frozen=True)
class ImageInfo:
    path: Path
    size: int  # bytes
    width: int
    height: int
    sha256: str
    dhash: int
    mtime: float

    @property
    def pixels(self) -> int:
        return self.width * self.height


def sha256_file(path: Path, chunk_size: int = 1 << 20) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def dhash(image: Image.Image, hash_size: int = HASH_SIZE) -> int:
    """Difference hash: compares each pixel with its right neighbour.

    Robust to resizing, re-encoding and small colour changes.
    """
    gray = image.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
    px = gray.tobytes()  # row-major, one byte per pixel
    width = hash_size + 1
    value = 0
    for row in range(hash_size):
        base = row * width
        for col in range(hash_size):
            value = (value << 1) | (px[base + col] > px[base + col + 1])
    return value


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def analyze(path: Path) -> ImageInfo:
    """Read ``path`` and compute its hashes. Raises on unreadable images."""
    stat = path.stat()
    with Image.open(path) as img:
        img = ImageOps.exif_transpose(img)
        width, height = img.size
        perceptual = dhash(img)
    return ImageInfo(
        path=path,
        size=stat.st_size,
        width=width,
        height=height,
        sha256=sha256_file(path),
        dhash=perceptual,
        mtime=stat.st_mtime,
    )
