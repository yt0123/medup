"""Command-line entry point."""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import click

from . import __version__
from .actions import delete_file, move_file
from .dedup import KEEP_STRATEGIES, DuplicateGroup, find_duplicates
from .hashing import ImageInfo, analyze
from .scanner import iter_images


def _safe_analyze(path: Path) -> tuple[Path, ImageInfo | Exception]:
    try:
        return path, analyze(path)
    except Exception as exc:  # corrupt or unsupported files must not stop the scan
        return path, exc


def collect(
    paths: Sequence[Path], *, recursive: bool, jobs: int, progress: bool = True
) -> list[ImageInfo]:
    """Find and analyse images, showing progress on stderr.

    Warnings are printed after the progress bar so they don't break it up.
    Click hides the bar by itself when stderr is not a terminal.
    """
    if progress:
        click.echo("Finding images...", err=True)
    files = list(iter_images(paths, recursive=recursive))

    images: list[ImageInfo] = []
    failures: list[tuple[Path, Exception]] = []
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool, click.progressbar(
        pool.map(_safe_analyze, files),
        length=len(files),
        label=f"Hashing {len(files)} images",
        hidden=not progress,
        file=sys.stderr,
        show_pos=True,
        show_eta=True,
    ) as results:
        # Iterate the bar itself to the end: it counts an item only when asked
        # for the next one, so stopping early (e.g. via zip) leaves it at N-1.
        for path, result in results:
            if isinstance(result, Exception):
                failures.append((path, result))
            else:
                images.append(result)

    for path, exc in failures:
        click.echo(f"warning: skipping {path}: {exc}", err=True)
    return images


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def print_text_report(groups: Sequence[DuplicateGroup], scanned: int) -> None:
    for g in groups:
        k = g.keep
        click.echo(f"keep  {k.path}  ({k.width}x{k.height}, {human_size(k.size)})")
        for d in g.duplicates:
            click.echo(f"  dup {d.path}  ({d.width}x{d.height}, {human_size(d.size)})")
        click.echo()
    dup_count = sum(len(g.duplicates) for g in groups)
    reclaim = sum(g.reclaimable_bytes for g in groups)
    click.echo(f"Scanned {scanned} images: {len(groups)} duplicate group(s), "
               f"{dup_count} duplicate file(s), {human_size(reclaim)} reclaimable.")


def json_report(groups: Sequence[DuplicateGroup], scanned: int) -> dict:
    def item(i: ImageInfo) -> dict:
        return {"path": str(i.path), "width": i.width, "height": i.height,
                "bytes": i.size, "sha256": i.sha256, "dhash": f"{i.dhash:016x}"}

    return {
        "scanned": scanned,
        "groups": [
            {"keep": item(g.keep), "duplicates": [item(d) for d in g.duplicates]}
            for g in groups
        ],
    }


def apply_action(groups: Sequence[DuplicateGroup], move_dir: Path | None) -> int:
    """Delete the duplicates, or move them into ``move_dir``. Returns the failure count."""
    failures = 0
    for g in groups:
        for d in g.duplicates:
            try:
                if move_dir:
                    dest = move_file(d.path, move_dir)
                    click.echo(f"moved   {d.path} -> {dest}", err=True)
                else:
                    delete_file(d.path)
                    click.echo(f"deleted {d.path}", err=True)
            except OSError as exc:
                failures += 1
                click.echo(f"error: {d.path}: {exc}", err=True)
    return failures


@click.command(
    context_settings={"help_option_names": ["-h", "--help"]},
    help="Find duplicate images in PATHS. Reports only, unless --delete or --move is given.",
)
@click.argument(
    "paths", nargs=-1, required=True,
    type=click.Path(exists=True, path_type=Path),
)
@click.option(
    "-t", "--threshold", type=click.IntRange(0, 64), default=0, show_default=True,
    help="Max perceptual-hash distance to treat images as duplicates. "
         "0 = byte-identical only; ~5 catches resized/re-encoded copies; "
         "above ~10 gives false positives.",
)
@click.option(
    "-k", "--keep", type=click.Choice(sorted(KEEP_STRATEGIES)), default="best", show_default=True,
    help="Which copy to keep. best = highest resolution, then largest file.",
)
@click.option("-r", "--recursive", is_flag=True,
              help="Also scan subdirectories (default: only the given directories).")
@click.option("--delete", is_flag=True, help="Delete the duplicate copies.")
@click.option("--move", "move_dir", metavar="DIR",
              type=click.Path(file_okay=False, path_type=Path),
              help="Move the duplicate copies into DIR.")
@click.option("-y", "--yes", is_flag=True, help="Do not ask for confirmation.")
@click.option("--json", "as_json", is_flag=True, help="Print the report as JSON.")
@click.option("-j", "--jobs", type=click.IntRange(min=1), default=os.cpu_count() or 4,
              show_default=True, help="Number of files to analyse in parallel.")
@click.option("--progress/--no-progress", default=True, show_default=True,
              help="Show progress on stderr (hidden automatically when not a terminal).")
@click.version_option(__version__, prog_name="imgdup")
@click.pass_context
def main(
    ctx: click.Context,
    paths: tuple[Path, ...],
    threshold: int,
    keep: str,
    recursive: bool,
    delete: bool,
    move_dir: Path | None,
    yes: bool,
    as_json: bool,
    jobs: int,
    progress: bool,
) -> None:
    if delete and move_dir:
        raise click.UsageError("--delete and --move cannot be used together.")
    if move_dir:
        move_dir = move_dir.resolve()

    images = collect(paths, recursive=recursive, jobs=jobs, progress=progress)
    if move_dir:
        # Never treat files already in the destination as candidates.
        images = [i for i in images if not i.path.is_relative_to(move_dir)]
    groups = find_duplicates(images, threshold=threshold, keep=keep)

    if as_json:
        click.echo(json.dumps(json_report(groups, len(images)), indent=2))
    else:
        print_text_report(groups, len(images))

    if not groups or not (delete or move_dir):
        return
    count = sum(len(g.duplicates) for g in groups)
    verb = f"Move {count} files to {move_dir}" if move_dir else f"Delete {count} files"
    if not yes:
        # Prompt on stderr so stdout stays clean for --json.
        click.confirm(f"{verb}?", abort=True, err=True)
    if apply_action(groups, move_dir):
        ctx.exit(1)


if __name__ == "__main__":
    main()
