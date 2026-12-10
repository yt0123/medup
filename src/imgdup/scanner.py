"""Find image files on disk."""

from __future__ import annotations

import os
from collections.abc import Iterable, Iterator
from pathlib import Path

IMAGE_EXTENSIONS = frozenset(
    {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tif", ".tiff", ".webp", ".heic", ".heif"}
)


def iter_images(
    roots: Iterable[Path],
    *,
    recursive: bool = False,
    extensions: frozenset[str] = IMAGE_EXTENSIONS,
) -> Iterator[Path]:
    """Yield each image file under ``roots`` once, as a resolved path.

    Symlinks are not followed, so a file is never counted twice through a link.
    """
    seen: set[Path] = set()
    for root in roots:
        root = Path(root)
        if root.is_file():
            candidates: Iterable[Path] = [root]
        elif recursive:
            candidates = (
                Path(dirpath) / name
                for dirpath, _dirs, files in os.walk(root)
                for name in files
            )
        else:
            candidates = root.iterdir()
        for path in candidates:
            if path.is_symlink() or not path.is_file():
                continue
            if path.suffix.lower() not in extensions:
                continue
            resolved = path.resolve()
            if resolved not in seen:
                seen.add(resolved)
                yield resolved
