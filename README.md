# imgdup

Find and remove duplicate images from the command line.

- **Exact duplicates**: byte-identical files, matched by SHA-256.
- **Near duplicates** (`--threshold N`): resized, re-encoded or slightly edited
  copies, matched by a 64-bit perceptual difference hash (dHash).

It only reports by default. Nothing changes on disk unless you pass `--delete` or `--move`.

## Install

```sh
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'      # or: pipx install .
```

HEIC/HEIF (iPhone photos) is supported out of the box via `pillow-heif`.

## Usage

```sh
imgdup ~/Pictures                       # report byte-identical duplicates
imgdup ~/Pictures -t 5                  # also catch resized / re-compressed copies
imgdup ~/Pictures -t 5 --move ~/dups    # move duplicates aside (asks first)
imgdup ~/Pictures --delete --yes        # delete duplicates without asking
imgdup ~/Pictures --json > report.json  # machine-readable report
```

| Option | Meaning |
| --- | --- |
| `-t, --threshold N` | Max hash distance (0–64). `0` = exact only (default). About `5` works well; above `10` gives false positives. |
| `-k, --keep` | Which copy survives: `best` (highest resolution, then largest file, the default), `oldest`, `newest`, `shortest-path`. |
| `--delete` / `--move DIR` | Act on the duplicates. Files already inside `DIR` are ignored. |
| `-y, --yes` | Skip the confirmation prompt. |
| `-r, --recursive` | Also scan subdirectories. Off by default: only the given directories are scanned. |
| `-j, --jobs N` | Parallel workers for hashing. |
| `--no-progress` | Hide the progress bar (it is shown on stderr, and hidden automatically when not a terminal). |

Grouping is transitive: if A is close to B and B is close to C, all three end up in one group.

## Development

```sh
.venv/bin/pytest
```
