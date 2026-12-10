"""Perceptual hashing for images."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

from ..media import MediaFile, human_size, sha256_file

register_heif_opener()  # Lets Pillow open HEIC/HEIF (e.g. iPhone photos).

HASH_SIZE = 8  # dHash of 8x8 = 64 bits.


@dataclass(frozen=True)
class ImageInfo(MediaFile):
    width: int
    height: int
    dhash: int

    @property
    def quality(self) -> int:
        return self.width * self.height

    def details(self) -> str:
        return f"{self.width}x{self.height}, {human_size(self.size)}"

    def to_dict(self) -> dict:
        return {**super().to_dict(), "width": self.width, "height": self.height,
                "dhash": f"{self.dhash:016x}"}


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
        mtime=stat.st_mtime,
        sha256=sha256_file(path),
        width=width,
        height=height,
        dhash=perceptual,
    )
