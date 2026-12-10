"""Near-duplicate videos by sampling frames with ffmpeg.

Each video is sampled at ``samples`` evenly spaced points; each frame gets a
64-bit dHash. The distance between two videos is the mean Hamming distance
of their frames at the same positions, so it uses the same 0-64 scale as
images. Only videos of about the same length are compared, since frames
taken at the same relative position only line up when lengths match.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from ..media import MediaFile, human_size
from ..perceptual import HASH_SIZE, dhash_from_gray, hamming

DEFAULT_SAMPLES = 10
# Two videos are compared only if their durations differ by at most this
# much: the larger of 1 second and 2% of the longer one.
DURATION_TOLERANCE_SECONDS = 1.0
DURATION_TOLERANCE_RATIO = 0.02

REQUIRED_TOOLS = ("ffmpeg", "ffprobe")


def missing_tools() -> list[str]:
    """The ffmpeg tools this module needs that are not on PATH."""
    return [tool for tool in REQUIRED_TOOLS if shutil.which(tool) is None]


@dataclass(frozen=True)
class VideoInfo(MediaFile):
    width: int
    height: int
    duration: float  # seconds
    frame_hashes: tuple[int, ...]

    @property
    def quality(self) -> int:
        return self.width * self.height

    def details(self) -> str:
        return f"{self.width}x{self.height}, {self.duration:.1f}s, {human_size(self.size)}"

    def to_dict(self) -> dict:
        return {**super().to_dict(), "width": self.width, "height": self.height,
                "duration": round(self.duration, 3),
                "frame_hashes": [f"{h:016x}" for h in self.frame_hashes]}


def _run(cmd: list[str]) -> bytes:
    result = subprocess.run(cmd, capture_output=True, check=False)
    if result.returncode != 0:
        message = result.stderr.decode(errors="replace").strip().splitlines()
        raise RuntimeError(f"{cmd[0]} failed: {message[-1] if message else 'unknown error'}")
    return result.stdout


def probe(path: Path) -> tuple[int, int, float]:
    """Width, height and duration (seconds) of the first video stream."""
    out = _run([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height:format=duration",
        "-of", "json", str(path),
    ])
    data = json.loads(out)
    if not data.get("streams"):
        raise RuntimeError("no video stream")
    stream = data["streams"][0]
    duration = float(data.get("format", {}).get("duration") or 0)
    if duration <= 0:
        raise RuntimeError("unknown duration")
    return int(stream["width"]), int(stream["height"]), duration


def frame_hash(path: Path, seconds: float) -> int:
    """dHash of the frame at ``seconds``, scaled down by ffmpeg itself."""
    width = HASH_SIZE + 1
    px = _run([
        "ffmpeg", "-v", "error", "-ss", f"{seconds:.3f}", "-i", str(path),
        "-frames:v", "1", "-vf", f"scale={width}:{HASH_SIZE}:flags=area,format=gray",
        "-f", "rawvideo", "-",
    ])
    if not px:
        raise RuntimeError(f"no frame at {seconds:.1f}s")
    return dhash_from_gray(px[: width * HASH_SIZE])


def sample_positions(duration: float, samples: int) -> list[float]:
    """Evenly spaced timestamps, avoiding the very first and last frame."""
    return [(i + 0.5) / samples * duration for i in range(samples)]


def analyze(path: Path, samples: int = DEFAULT_SAMPLES) -> VideoInfo:
    width, height, duration = probe(path)
    hashes = tuple(frame_hash(path, t) for t in sample_positions(duration, samples))
    stat = path.stat()
    return VideoInfo(
        path=path, size=stat.st_size, mtime=stat.st_mtime,
        sha256=None,  # identical files are found through distance 0 instead
        width=width, height=height, duration=duration, frame_hashes=hashes,
    )


def durations_match(a: float, b: float) -> bool:
    tolerance = max(DURATION_TOLERANCE_SECONDS, DURATION_TOLERANCE_RATIO * max(a, b))
    return abs(a - b) <= tolerance


def distance(a: VideoInfo, b: VideoInfo) -> float:
    """Mean Hamming distance of frames at the same positions (0-64)."""
    pairs = list(zip(a.frame_hashes, b.frame_hashes, strict=True))
    return sum(hamming(x, y) for x, y in pairs) / len(pairs)


def similar_pairs(videos: Sequence[VideoInfo], threshold: float) -> Iterator[tuple[int, int]]:
    """Yield index pairs of videos within ``threshold`` of each other.

    Videos are sorted by duration, so each one is compared only with the
    following videos of about the same length.
    """
    order = sorted(range(len(videos)), key=lambda i: videos[i].duration)
    for pos, i in enumerate(order):
        for j in order[pos + 1:]:
            if not durations_match(videos[i].duration, videos[j].duration):
                break
            if distance(videos[i], videos[j]) <= threshold:
                yield i, j
