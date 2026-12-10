# medup

Find and remove duplicate media files (photos and videos) from the command line.

- **Images** (`medup image`)
  - Exact duplicates: byte-identical files, matched by SHA-256.
  - Near duplicates (`--threshold N`): resized, re-encoded or slightly edited
    copies, matched by a 64-bit perceptual difference hash (dHash).
- **Videos** (`medup video`)
  - Exact duplicates only. Only files that share their size with another video
    are hashed, so large libraries are read as little as possible.

It only reports by default. Nothing changes on disk unless you pass `--delete` or `--move`.

## Install

```sh
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'      # or: pipx install .
```

HEIC/HEIF (iPhone photos) is supported out of the box via `pillow-heif`.

## Usage

```sh
medup image ~/Pictures                       # report byte-identical duplicate images
medup image ~/Pictures -t 5                  # also catch resized / re-compressed copies
medup image -r ~/Pictures -t 5 --move ~/dups # include subfolders, move duplicates aside (asks first)
medup video -r ~/Movies                      # report byte-identical duplicate videos
medup video ~/Movies --delete --yes          # delete duplicate videos without asking
medup image ~/Pictures --json > report.json  # machine-readable report
```

Options shared by both subcommands:

| Option | Meaning |
| --- | --- |
| `-k, --keep` | Which copy survives: `best` (the default: highest resolution for images, then largest file, then oldest), `oldest`, `newest`, `shortest-path`. |
| `--delete` / `--move DIR` | Act on the duplicates. Files already inside `DIR` are ignored. |
| `-y, --yes` | Skip the confirmation prompt. |
| `-r, --recursive` | Also scan subdirectories. Off by default: only the given directories are scanned. |
| `--json` | Print the report as JSON. |
| `-j, --jobs N` | Parallel workers for hashing. |
| `--no-progress` | Hide the progress bar (it is shown on stderr, and hidden automatically when not a terminal). |

`medup image` only:

| Option | Meaning |
| --- | --- |
| `-t, --threshold N` | Max hash distance (0–64). `0` = exact only (default). About `5` works well; above `10` gives false positives. |

Grouping is transitive: if A is close to B and B is close to C, all three end up in one group.

## Supported files

Files are picked by extension (case-insensitive); any other file is ignored.

| Subcommand | Extensions |
| --- | --- |
| `image` | `.jpg .jpeg .png .gif .bmp .tif .tiff .webp .heic .heif` |
| `video` | `.mp4 .m4v .mov .avi .mkv .webm .wmv .flv .mpg .mpeg .3gp .mts .m2ts` |

`.ts` (MPEG transport stream) is left out of the video list because it clashes with TypeScript files.

## Development

```sh
.venv/bin/pytest
```
