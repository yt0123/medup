"""What every media file has in common, whatever its type."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class MediaFile:
    path: Path
    size: int  # bytes
    mtime: float
    sha256: str | None  # None when the content was not hashed

    @property
    def quality(self) -> int:
        """Higher is better when choosing which copy to keep. 0 = unknown."""
        return 0

    def details(self) -> str:
        """Short human-readable description for the text report."""
        return human_size(self.size)

    def to_dict(self) -> dict:
        return {"path": str(self.path), "bytes": self.size, "sha256": self.sha256}


def sha256_file(path: Path, chunk_size: int = 1 << 20) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def analyze_file(path: Path) -> MediaFile:
    """Size, mtime and content hash; enough to find byte-identical copies."""
    stat = path.stat()
    return MediaFile(path=path, size=stat.st_size, mtime=stat.st_mtime, sha256=sha256_file(path))


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"
