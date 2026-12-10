import io
from pathlib import Path

from medup.cli import analyze_all
from medup.dedup import group_duplicates
from medup.media import MediaFile, analyze_file
from medup.scanner import iter_files


def mf(name: str, sha: str | None = None, size=1000, mtime=0.0) -> MediaFile:
    return MediaFile(Path(f"/x/{name}"), size=size, mtime=mtime, sha256=sha or name)


# --- grouping ----------------------------------------------------------------

def test_exact_duplicates_grouped_by_sha():
    groups = group_duplicates([mf("a", "same"), mf("b", "same"), mf("c")])
    assert len(groups) == 1
    assert {f.path.name for f in [groups[0].keep, *groups[0].duplicates]} == {"a", "b"}


def test_links_are_merged_transitively():
    files = [mf("a"), mf("b"), mf("c"), mf("alone")]
    (group,) = group_duplicates(files, links=[(0, 1), (1, 2)])
    assert {f.path.name for f in [group.keep, *group.duplicates]} == {"a", "b", "c"}


def test_keep_best_prefers_larger_then_older():
    small = mf("small", "s", size=10)
    big_new = mf("big_new", "s", size=99, mtime=200)
    big_old = mf("big_old", "s", size=99, mtime=100)
    (group,) = group_duplicates([small, big_new, big_old])
    assert group.keep is big_old
    assert group.reclaimable_bytes == 10 + 99


def test_keep_oldest_and_newest():
    new, old = mf("new", "s", mtime=200), mf("old", "s", mtime=100)
    assert group_duplicates([new, old], keep="oldest")[0].keep is old
    assert group_duplicates([new, old], keep="newest")[0].keep is new


# --- scanning ----------------------------------------------------------------

def test_scanner_filters_extensions_and_dedupes_paths(tmp_path):
    (tmp_path / "sub").mkdir()
    for name in ["a.png", "sub/b.JPG", "notes.txt", "clip.mp4"]:
        (tmp_path / name).write_bytes(b"x")
    exts = frozenset({".png", ".jpg"})
    found = sorted(p.name for p in iter_files([tmp_path, tmp_path / "a.png"], exts, recursive=True))
    assert found == ["a.png", "b.JPG"]
    assert [p.name for p in iter_files([tmp_path], exts)] == ["a.png"]


# --- analysing with progress -------------------------------------------------

class FakeTTY(io.StringIO):
    def isatty(self):
        return True


def test_progress_bar_reaches_total_and_failures_are_reported(tmp_path, monkeypatch):
    files = []
    for name in ["a", "b", "c"]:
        (tmp_path / name).write_bytes(name.encode())
        files.append(tmp_path / name)
    files.append(tmp_path / "missing")  # analyze_file will raise on this one

    fake = FakeTTY()
    monkeypatch.setattr("sys.stderr", fake)
    result = analyze_all(files, analyze_file, noun="files", jobs=2)

    assert len(result) == 3
    assert "4/4" in fake.getvalue()
    assert "skipping" in fake.getvalue()
