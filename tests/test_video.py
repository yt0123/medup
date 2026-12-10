import json

from medup import video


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
    assert "Hashing 3 videos" in result.stderr


def test_cli_video_delete(tmp_path, cli):
    lib = tmp_path / "videos"
    write(lib / "a.mp4", b"x" * 100)
    write(lib / "b.mp4", b"x" * 100)
    assert cli("video", lib, "--delete", "--yes").exit_code == 0
    assert len(list(lib.iterdir())) == 1


def test_video_has_no_threshold_option(tmp_path, cli):
    assert cli("video", tmp_path, "-t", "5").exit_code == 2
