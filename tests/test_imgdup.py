import json
import shutil
from pathlib import Path

from click.testing import CliRunner
from PIL import Image

from imgdup.cli import main
from imgdup.dedup import find_duplicates
from imgdup.hashing import ImageInfo, analyze, hamming
from imgdup.scanner import iter_images


def info(name: str, dhash: int, sha: str | None = None, w=100, h=100, size=1000, mtime=0.0):
    return ImageInfo(Path(f"/x/{name}"), size, w, h, sha or name, dhash, mtime)


# --- grouping -------------------------------------------------------------

def test_exact_duplicates_grouped_by_sha():
    images = [info("a", 0b1, sha="same"), info("b", 0b1111, sha="same"), info("c", 0b1)]
    groups = find_duplicates(images, threshold=0)
    assert len(groups) == 1
    assert {i.path.name for i in [groups[0].keep, *groups[0].duplicates]} == {"a", "b"}


def test_threshold_groups_near_duplicates_transitively():
    images = [info("a", 0b0000), info("b", 0b0011), info("c", 0b1111), info("far", 2**64 - 1)]
    groups = find_duplicates(images, threshold=2)
    assert len(groups) == 1
    assert {i.path.name for i in [groups[0].keep, *groups[0].duplicates]} == {"a", "b", "c"}


def test_keep_best_prefers_resolution_then_size():
    small = info("small", 0, sha="s", w=10, h=10, size=9999)
    big = info("big", 0, sha="s", w=100, h=100, size=10)
    (group,) = find_duplicates([small, big])
    assert group.keep is big
    assert group.reclaimable_bytes == 9999


def test_keep_oldest():
    new = info("new", 0, sha="s", mtime=200)
    old = info("old", 0, sha="s", mtime=100)
    (group,) = find_duplicates([new, old], keep="oldest")
    assert group.keep is old


# --- hashing ---------------------------------------------------------------

def test_resized_and_reencoded_image_has_close_dhash(tmp_path, make_img):
    original = make_img(tmp_path / "orig.png", size=(400, 300), seed=1)
    Image.open(original).resize((200, 150)).convert("RGB").save(tmp_path / "small.jpg", quality=70)
    different = make_img(tmp_path / "other.png", seed=5)

    a, b, c = analyze(original), analyze(tmp_path / "small.jpg"), analyze(different)
    assert hamming(a.dhash, b.dhash) <= 5
    assert hamming(a.dhash, c.dhash) > 10


def test_scanner_filters_extensions_and_dedupes_paths(tmp_path, make_img):
    make_img(tmp_path / "a.png")
    make_img(tmp_path / "sub" / "b.JPG", fmt="JPEG")
    (tmp_path / "notes.txt").write_text("hi")
    found = sorted(p.name for p in iter_images([tmp_path, tmp_path / "a.png"], recursive=True))
    assert found == ["a.png", "b.JPG"]
    assert [p.name for p in iter_images([tmp_path])] == ["a.png"]


# --- CLI ---------------------------------------------------------------------

def run(*args, input=None):
    return CliRunner().invoke(main, [str(a) for a in args], input=input)


def _library(tmp_path, make_img):
    lib = tmp_path / "lib"
    make_img(lib / "a.png", seed=1)
    shutil.copy(lib / "a.png", lib / "a_copy.png")
    make_img(lib / "unique.png", seed=7)
    return lib


def test_cli_reports_without_touching_files(tmp_path, make_img):
    lib = _library(tmp_path, make_img)
    result = run(lib, "--json")
    assert result.exit_code == 0
    report = json.loads(result.stdout)
    assert report["scanned"] == 3
    assert len(report["groups"]) == 1
    assert len(list(lib.iterdir())) == 3


def test_cli_scans_subdirectories_only_with_recursive(tmp_path, make_img):
    lib = _library(tmp_path, make_img)
    (lib / "sub").mkdir()
    shutil.copy(lib / "unique.png", lib / "sub" / "unique.png")
    flat = json.loads(run(lib, "--json").stdout)
    deep = json.loads(run(lib, "--json", "-r").stdout)
    assert (flat["scanned"], len(flat["groups"])) == (3, 1)
    assert (deep["scanned"], len(deep["groups"])) == (4, 2)


def test_cli_delete(tmp_path, make_img):
    lib = _library(tmp_path, make_img)
    assert run(lib, "--delete", "--yes").exit_code == 0
    assert sorted(p.name for p in lib.iterdir()) == ["a.png", "unique.png"]


def test_cli_move_into_subdir_ignores_destination(tmp_path, make_img):
    lib = _library(tmp_path, make_img)
    trash = lib / "dups"
    assert run(lib, "--move", trash, "--yes").exit_code == 0
    assert [p.name for p in trash.iterdir()] == ["a_copy.png"]
    # Running again must not treat the moved file as a new duplicate.
    assert run(lib, "--move", trash, "--yes").exit_code == 0
    assert [p.name for p in trash.iterdir()] == ["a_copy.png"]


def test_cli_confirmation(tmp_path, make_img):
    lib = _library(tmp_path, make_img)
    assert run(lib, "--delete", input="n\n").exit_code == 1
    assert len(list(lib.iterdir())) == 3
    assert run(lib, "--delete", input="y\n").exit_code == 0
    assert len(list(lib.iterdir())) == 2


def test_cli_json_stays_clean_when_prompting(tmp_path, make_img):
    lib = _library(tmp_path, make_img)
    result = run(lib, "--json", "--delete", input="y\n")
    assert result.exit_code == 0
    json.loads(result.stdout)


def test_cli_skips_corrupt_files(tmp_path, make_img):
    lib = _library(tmp_path, make_img)
    (lib / "broken.jpg").write_bytes(b"not an image")
    result = run(lib)
    assert result.exit_code == 0
    assert "skipping" in result.stderr


def test_cli_rejects_bad_usage(tmp_path, make_img):
    lib = _library(tmp_path, make_img)
    assert run(lib, "--delete", "--move", tmp_path / "d").exit_code == 2
    assert run(lib, "-t", "65").exit_code == 2
    assert run(tmp_path / "missing").exit_code == 2


def test_heic_is_read_and_matches_its_jpeg_copy(tmp_path, make_img):
    src = make_img(tmp_path / "photo.png", size=(400, 300), seed=3)
    Image.open(src).save(tmp_path / "photo.heic")
    Image.open(src).convert("RGB").save(tmp_path / "photo.jpg", quality=80)

    heic, jpg = analyze(tmp_path / "photo.heic"), analyze(tmp_path / "photo.jpg")
    assert (heic.width, heic.height) == (400, 300)
    assert hamming(heic.dhash, jpg.dhash) <= 5


def test_cli_progress_goes_to_stderr_and_can_be_disabled(tmp_path, make_img):
    lib = _library(tmp_path, make_img)
    (lib / "broken.jpg").write_bytes(b"not an image")

    shown = run(lib, "--json")
    json.loads(shown.stdout)  # progress never pollutes stdout
    assert "Hashing 4 images" in shown.stderr
    assert "skipping" in shown.stderr

    quiet = run(lib, "--json", "--no-progress")
    assert "Hashing" not in quiet.stderr
    assert "skipping" in quiet.stderr  # warnings are still reported


def test_progress_bar_reaches_total(tmp_path, make_img, monkeypatch):
    import io

    from imgdup.cli import collect

    class FakeTTY(io.StringIO):
        def isatty(self):
            return True

    lib = _library(tmp_path, make_img)
    fake = FakeTTY()
    monkeypatch.setattr("sys.stderr", fake)
    assert len(collect([lib], recursive=False, jobs=2)) == 3
    assert "3/3" in fake.getvalue()
