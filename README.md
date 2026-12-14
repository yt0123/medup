# medup

Find and remove duplicate media files (photos and videos) from the command line.

- **Images** (`medup image`)
  - Exact duplicates: byte-identical files, matched by SHA-256.
  - Near duplicates (`--threshold N`): resized, re-encoded or slightly edited
    copies, matched by a 64-bit perceptual difference hash (dHash).
- **Videos** (`medup video`)
  - Exact duplicates: byte-identical files, matched by SHA-256. Only files that
    share their size with another video are hashed, so large libraries are read
    as little as possible.
  - Near duplicates (`--threshold N`, needs [ffmpeg](https://ffmpeg.org)):
    re-encoded, resized or re-tagged copies, matched by sampling frames.

It only reports by default. Nothing changes on disk unless you pass `--delete` or `--move`.

## Install

```sh
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'      # or: pipx install .
```

With [direnv](https://direnv.net), run `direnv allow` once. After that, `.venv` is activated whenever you `cd` into the repo, so `pip`, `pytest` and `medup` work without the `.venv/bin/` prefix.

HEIC/HEIF (iPhone photos) is supported out of the box via `pillow-heif`.

`ffmpeg` (with `ffprobe`) is optional. It is only needed for `medup video --threshold`:

```sh
brew install ffmpeg        # macOS
sudo apt install ffmpeg    # Debian / Ubuntu
```

## Usage

```sh
medup image ~/Pictures                       # report byte-identical duplicate images
medup image ~/Pictures -t 5                  # also catch resized / re-compressed copies
medup image -r ~/Pictures -t 5 --move ~/dups # include subfolders, move duplicates aside (asks first)
medup video -r ~/Movies                      # report byte-identical duplicate videos
medup video ~/Movies --delete --yes          # delete duplicate videos without asking
medup video -r ~/Movies -t 5                 # also catch re-encoded / resized videos (ffmpeg)
medup video -r ~/Movies -t 5 -s 20           # sample 20 frames per video instead of 10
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

`medup video` only:

| Option | Meaning |
| --- | --- |
| `-t, --threshold N` | Max mean frame distance (0–64), same scale as images. `0` = exact only (default). Above `0`, frames are sampled with ffmpeg; about `5` works well. |
| `-s, --samples N` | Frames to sample per video with `-t` (default `10`). More is more accurate but slower. |

## How matching works

### Grouping near duplicates (images and videos)

With `-t`, files are grouped in chains: if A is close to B and B is close to C,
all three end up in one group, even when A and C are further apart than the
threshold. A high threshold can therefore link a long chain of slightly different
files into one big group, so check large groups before using `--delete`.

### Video sampling

Each video gets `N` frames at evenly spaced points (5%, 15%, … 95% of its length
for 10 samples), and each frame gets a 64-bit dHash, as images do. The distance
between two videos is the average Hamming distance of their frames at the same
positions. Only videos of about the same length are compared (within 1 second or
2%, whichever is larger), so a copy trimmed by more than that is not matched.

Sampling reads only parts of each file, but has to run on every video, so it is
slower than exact matching: roughly 1 to 2 seconds per video on a local disk.

## Supported files

Files are picked by extension (case-insensitive); any other file is ignored.

| Subcommand | Extensions |
| --- | --- |
| `image` | `.jpg .jpeg .png .gif .bmp .tif .tiff .webp .heic .heif` |
| `video` | `.mp4 .m4v .mov .avi .mkv .webm .wmv .flv .mpg .mpeg .3gp .mts .m2ts` |

`.ts` (MPEG transport stream) is left out of the video list because it clashes with TypeScript files.

## Development

```sh
.venv/bin/pytest    # or just `pytest` with direnv
```
