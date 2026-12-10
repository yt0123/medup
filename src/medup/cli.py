"""Command-line entry point, shared by all media types."""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path

import click

from . import __version__, image, video
from .actions import delete_file, move_file
from .dedup import KEEP_STRATEGIES, DuplicateGroup
from .media import MediaFile, human_size
from .scanner import iter_files


@dataclass(frozen=True)
class MediaKind:
    """Everything the shared CLI needs to know about one media type."""

    noun: str  # plural, for messages: "images"
    extensions: frozenset[str]
    analyze: Callable[[Path], MediaFile]
    find_duplicates: Callable[..., list[DuplicateGroup]]  # (files, *, keep) -> groups
    # Narrows the files worth analysing; the default analyses all of them.
    candidates: Callable[[list[Path]], list[Path]] = list
    # Why files left out by ``candidates`` need no analysis, for the progress output.
    skip_reason: str = ""


def _safe_analyze(
    analyze: Callable[[Path], MediaFile], path: Path
) -> tuple[Path, MediaFile | Exception]:
    try:
        return path, analyze(path)
    except Exception as exc:  # corrupt or unsupported files must not stop the scan
        return path, exc


def analyze_all(
    files: Sequence[Path],
    analyze: Callable[[Path], MediaFile],
    *,
    noun: str,
    jobs: int,
    progress: bool = True,
) -> list[MediaFile]:
    """Analyse ``files`` in parallel, showing progress on stderr.

    Warnings are printed after the progress bar so they don't break it up.
    Click hides the bar by itself when stderr is not a terminal.
    """
    if not files:
        return []
    results_ok: list[MediaFile] = []
    failures: list[tuple[Path, Exception]] = []
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool, click.progressbar(
        pool.map(partial(_safe_analyze, analyze), files),
        length=len(files),
        label=f"Hashing {len(files)} {noun}",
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
                results_ok.append(result)

    for path, exc in failures:
        click.echo(f"warning: skipping {path}: {exc}", err=True)
    return results_ok


def print_text_report(groups: Sequence[DuplicateGroup], scanned: int, noun: str) -> None:
    for g in groups:
        click.echo(f"keep  {g.keep.path}  ({g.keep.details()})")
        for d in g.duplicates:
            click.echo(f"  dup {d.path}  ({d.details()})")
        click.echo()
    dup_count = sum(len(g.duplicates) for g in groups)
    reclaim = sum(g.reclaimable_bytes for g in groups)
    click.echo(f"Scanned {scanned} {noun}: {len(groups)} duplicate group(s), "
               f"{dup_count} duplicate file(s), {human_size(reclaim)} reclaimable.")


def json_report(groups: Sequence[DuplicateGroup], scanned: int) -> dict:
    return {
        "scanned": scanned,
        "groups": [
            {"keep": g.keep.to_dict(), "duplicates": [d.to_dict() for d in g.duplicates]}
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


def run(
    ctx: click.Context,
    kind: MediaKind,
    *,
    paths: tuple[Path, ...],
    keep: str,
    recursive: bool,
    delete: bool,
    move_dir: Path | None,
    yes: bool,
    as_json: bool,
    jobs: int,
    progress: bool,
    **find_options,
) -> None:
    """The flow every subcommand shares: scan, analyse, group, report, act."""
    if delete and move_dir:
        raise click.UsageError("--delete and --move cannot be used together.")
    if move_dir:
        move_dir = move_dir.resolve()

    if progress:
        click.echo(f"Finding {kind.noun}...", err=True)
    files = list(iter_files(paths, kind.extensions, recursive=recursive))
    if move_dir:
        # Never treat files already in the destination as candidates.
        files = [f for f in files if not f.is_relative_to(move_dir)]

    to_analyse = kind.candidates(files)
    if progress and len(to_analyse) < len(files):
        click.echo(f"Skipping {len(files) - len(to_analyse)} of {len(files)} {kind.noun}: "
                   f"{kind.skip_reason}.", err=True)
    analysed = analyze_all(to_analyse, kind.analyze,
                           noun=kind.noun, jobs=jobs, progress=progress)
    groups = kind.find_duplicates(analysed, keep=keep, **find_options)

    if as_json:
        click.echo(json.dumps(json_report(groups, len(files)), indent=2))
    else:
        print_text_report(groups, len(files), kind.noun)

    if not groups or not (delete or move_dir):
        return
    count = sum(len(g.duplicates) for g in groups)
    verb = f"Move {count} files to {move_dir}" if move_dir else f"Delete {count} files"
    if not yes:
        # Prompt on stderr so stdout stays clean for --json.
        click.confirm(f"{verb}?", abort=True, err=True)
    if apply_action(groups, move_dir):
        ctx.exit(1)


def common_options(f: Callable) -> Callable:
    """Options and arguments every subcommand accepts."""
    decorators = [
        click.argument("paths", nargs=-1, required=True,
                       type=click.Path(exists=True, path_type=Path)),
        click.option("-k", "--keep", type=click.Choice(sorted(KEEP_STRATEGIES)),
                     default="best", show_default=True,
                     help="Which copy to keep. best = highest quality (resolution, "
                          "for images), then largest file, then oldest."),
        click.option("-r", "--recursive", is_flag=True,
                     help="Also scan subdirectories (default: only the given directories)."),
        click.option("--delete", is_flag=True, help="Delete the duplicate copies."),
        click.option("--move", "move_dir", metavar="DIR",
                     type=click.Path(file_okay=False, path_type=Path),
                     help="Move the duplicate copies into DIR."),
        click.option("-y", "--yes", is_flag=True, help="Do not ask for confirmation."),
        click.option("--json", "as_json", is_flag=True, help="Print the report as JSON."),
        click.option("-j", "--jobs", type=click.IntRange(min=1), default=os.cpu_count() or 4,
                     show_default=True, help="Number of files to analyse in parallel."),
        click.option("--progress/--no-progress", default=True, show_default=True,
                     help="Show progress on stderr (hidden automatically when not a terminal)."),
    ]
    for decorator in reversed(decorators):
        f = decorator(f)
    return f


IMAGE = MediaKind(
    noun="images",
    extensions=image.EXTENSIONS,
    analyze=image.analyze,
    find_duplicates=image.find_duplicates,
)

VIDEO = MediaKind(
    noun="videos",
    extensions=video.EXTENSIONS,
    analyze=video.analyze,
    find_duplicates=video.find_duplicates,
    candidates=video.candidates,
    skip_reason="no other video has the same size, so they cannot have an identical copy",
)


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(__version__, prog_name="medup")
def main() -> None:
    """Find duplicate media files. Reports only, unless --delete or --move is given."""


@main.command("image", short_help="Find duplicate images, exact or similar.")
@common_options
@click.option(
    "-t", "--threshold", type=click.IntRange(0, 64), default=0, show_default=True,
    help="Max perceptual-hash distance to treat images as duplicates. "
         "0 = byte-identical only; ~5 catches resized/re-encoded copies; "
         "above ~10 gives false positives.",
)
@click.pass_context
def image_command(ctx: click.Context, **options) -> None:
    """Find duplicate images in PATHS: exact copies, or similar ones with -t."""
    run(ctx, IMAGE, **options)


@main.command("video", short_help="Find duplicate videos, exact or similar (ffmpeg).")
@common_options
@click.option(
    "-t", "--threshold", type=click.IntRange(0, 64), default=0, show_default=True,
    help="Max mean frame distance to treat videos as duplicates. 0 = byte-identical "
         "only; above 0 samples frames with ffmpeg to catch re-encoded/resized copies.",
)
@click.option(
    "-s", "--samples", type=click.IntRange(1, 1000), default=None, metavar="N",
    help=f"Frames to sample per video with -t (default: {video.DEFAULT_SAMPLES}). "
         "More is more accurate but slower.",
)
@click.pass_context
def video_command(ctx: click.Context, threshold: int, samples: int | None, **options) -> None:
    """Find duplicate videos in PATHS.

    By default only byte-identical files. With -t, frames are sampled with
    ffmpeg to also find re-encoded or resized copies; this needs ffmpeg and
    ffprobe on PATH.
    """
    if samples is not None and threshold == 0:
        raise click.UsageError("--samples only applies with --threshold above 0.")
    kind = VIDEO
    if threshold > 0:
        if missing := video.missing_tools():
            raise click.ClickException(
                f"--threshold needs ffmpeg, but {' and '.join(missing)} "
                "could not be found on PATH. Install ffmpeg (e.g. `brew install ffmpeg` "
                "or `apt install ffmpeg`), or run without --threshold for exact matching."
            )
        kind = replace(
            VIDEO,
            analyze=partial(video.analyze_sampled, samples=samples or video.DEFAULT_SAMPLES),
            candidates=list,  # any video may be a near duplicate, whatever its size
        )
    run(ctx, kind, threshold=threshold, **options)


if __name__ == "__main__":
    main()
