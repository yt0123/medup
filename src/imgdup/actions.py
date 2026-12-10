"""What to do with the duplicate copies."""

from __future__ import annotations

import shutil
from pathlib import Path


def unique_destination(directory: Path, name: str) -> Path:
    """Return ``directory/name``, adding ``_1``, ``_2``... if it already exists."""
    candidate = directory / name
    stem, suffix = Path(name).stem, Path(name).suffix
    n = 1
    while candidate.exists():
        candidate = directory / f"{stem}_{n}{suffix}"
        n += 1
    return candidate


def delete_file(path: Path) -> Path | None:
    path.unlink()
    return None


def move_file(path: Path, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    dest = unique_destination(directory, path.name)
    shutil.move(str(path), dest)
    return dest
