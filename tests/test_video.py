import json
import shutil
import subprocess
from pathlib import Path

import pytest

from medup import video
from medup.video.sampling import VideoInfo, distance, durations_match, similar_pairs


def write(path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def test_candidates_drop_files_with_a_unique_size(tmp_path):
    a = write(tmp_path / "a.mp4", b"1234")
    b = write(tmp_path / "b.mov", b"abcd")  # same size as a, different content
    c = write(tmp_path / "c.mp4", b"123456")
    assert video.candidates([a, b, c]) == [a, b]


def test_cli_finds_identical_videos_only(tmp_path, cli):
    lib = tmp_path / "videos"
    write(lib / "trip.mp4", b"same bytes")
    write(lib / "trip copy.mp4", b"same bytes")
    write(lib / "other.mov", b"diff bytes")  # same size, different content
    write(lib / "long.mkv", b"a much longer file")
    write(lib / "notes.txt", b"same bytes")  # not a video

    result = cli("video", lib, "--json")
    assert result.exit_code == 0, result.output
    report = json.loads(result.stdout)
    assert report["scanned"] == 4
    (group,) = report["groups"]
    names = {group["keep"]["path"].rsplit("/", 1)[1]} | {
        d["path"].rsplit("/", 1)[1] for d in group["duplicates"]
    }
    assert names == {"trip.mp4", "trip copy.mp4"}
    # Only same-size files are hashed: 3 of the 4 videos.
    assert "Skipping 1 of 4 videos" in result.stderr
    assert "Hashing 3 videos" in result.stderr


def test_cli_hashes_nothing_when_all_sizes_differ(tmp_path, cli):
    write(tmp_path / "a.mp4", b"1")
    write(tmp_path / "b.mp4", b"22")
    result = cli("video", tmp_path)
    assert result.exit_code == 0
    assert "Skipping 2 of 2 videos" in result.stderr
    assert "Hashing" not in result.stderr


def test_cli_video_delete(tmp_path, cli):
    lib = tmp_path / "videos"
    write(lib / "a.mp4", b"x" * 100)
    write(lib / "b.mp4", b"x" * 100)
    assert cli("video", lib, "--delete", "--yes").exit_code == 0
    assert len(list(lib.iterdir())) == 1



# --- sampling: pure logic ----------------------------------------------------

def vinfo(name: str, duration: float, hashes: tuple[int, ...], w=640, h=480) -> VideoInfo:
    return VideoInfo(Path(f"/v/{name}"), size=1000, mtime=0.0, sha256=None,
                     width=w, height=h, duration=duration, frame_hashes=hashes)


def test_distance_is_mean_frame_hamming():
    a = vinfo("a", 10, (0b0000, 0b0000))
    b = vinfo("b", 10, (0b0011, 0b0001))  # 2 bits + 1 bit differ
    assert distance(a, b) == 1.5


def test_durations_match_within_one_second_or_two_percent():
    assert durations_match(10.0, 10.9)
    assert not durations_match(10.0, 11.5)
    assert durations_match(600.0, 611.0)  # 2% of 611 s is over 12 s


def test_similar_pairs_skips_videos_of_different_length():
    same = (0, 0, 0)
    videos = [vinfo("a", 10, same), vinfo("b", 10.2, same), vinfo("long", 60, same)]
    assert sorted(similar_pairs(videos, threshold=5)) == [(0, 1)]


def test_find_duplicates_keeps_highest_resolution():
    big = vinfo("big", 10, (0, 0), w=1920, h=1080)
    small = vinfo("small", 10, (1, 0), w=640, h=360)
    (group,) = video.find_duplicates([small, big], threshold=5)
    assert group.keep is big


# --- CLI options and missing ffmpeg ------------------------------------------

def test_samples_requires_threshold(tmp_path, cli):
    result = cli("video", tmp_path, "--samples", "5")
    assert result.exit_code == 2
    assert "--threshold" in result.output


def test_threshold_without_ffmpeg_errors_out(tmp_path, cli, monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda tool: None)
    result = cli("video", tmp_path, "-t", "5")
    assert result.exit_code == 1
    assert "ffmpeg" in result.output and "ffprobe" in result.output


def test_exact_mode_works_without_ffmpeg(tmp_path, cli, monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda tool: None)
    write(tmp_path / "a.mp4", b"same")
    write(tmp_path / "b.mp4", b"same")
    assert cli("video", tmp_path, "--json").exit_code == 0


# --- sampling with real ffmpeg -----------------------------------------------

needs_ffmpeg = pytest.mark.skipif(bool(video.missing_tools()), reason="ffmpeg not installed")


def ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


@pytest.fixture(scope="module")
def clips(tmp_path_factory) -> Path:
    """original, a smaller re-encode, a metadata-only copy, and a different clip."""
    d = tmp_path_factory.mktemp("clips")
    ffmpeg("-f", "lavfi", "-i", "testsrc=size=640x480:rate=25:duration=4",
           "-pix_fmt", "yuv420p", str(d / "original.mp4"))
    ffmpeg("-i", str(d / "original.mp4"), "-vf", "scale=320:240", "-crf", "35",
           str(d / "small.mp4"))
    ffmpeg("-i", str(d / "original.mp4"), "-c", "copy", "-metadata", "title=edited",
           str(d / "retagged.mov"))
    ffmpeg("-f", "lavfi", "-i", "mandelbrot=size=640x480:rate=25", "-t", "4",
           "-pix_fmt", "yuv420p", str(d / "other.mp4"))
    return d


@needs_ffmpeg
def test_sampling_matches_reencoded_and_retagged_copies(clips, cli):
    result = cli("video", clips, "-t", "5", "--json")
    assert result.exit_code == 0, result.output
    (group,) = json.loads(result.stdout)["groups"]
    names = {Path(group["keep"]["path"]).name} | {
        Path(d["path"]).name for d in group["duplicates"]
    }
    assert names == {"original.mp4", "small.mp4", "retagged.mov"}
    assert group["keep"]["width"] == 640  # the full-resolution copy wins


@needs_ffmpeg
def test_samples_option_sets_frames_per_video(clips):
    info = video.analyze_sampled(clips / "original.mp4", samples=3)
    assert len(info.frame_hashes) == 3
    assert (info.width, info.height) == (640, 480)
    assert 3.9 < info.duration < 4.1


@needs_ffmpeg
def test_unreadable_video_is_skipped_with_warning(tmp_path, cli):
    write(tmp_path / "broken.mp4", b"not a video")
    result = cli("video", tmp_path, "-t", "5")
    assert result.exit_code == 0
    assert "skipping" in result.stderr
