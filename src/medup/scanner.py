"""Find media files on disk."""

from __future__ import annotations

import os
from collections.abc import Iterable, Iterator
from pathlib import Path


def iter_files(
    roots: Iterable[Path],
    extensions: frozenset[str],
    *,
    recursive: bool = False,
) -> Iterator[Path]:
    """Yield each file under ``roots`` whose extension is in ``extensions``.

    Extensions are lower-case and include the dot (".jpg"). Each file is
    yielded once, as a resolved path. Symlinks are not followed, so a file
    is never counted twice through a link.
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
