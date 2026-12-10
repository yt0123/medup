from pathlib import Path

from PIL import Image

from medup.image import ImageInfo, analyze, find_duplicates
from medup.image.hashing import hamming


def info(name: str, dhash: int, sha: str | None = None, w=100, h=100, size=1000, mtime=0.0):
    return ImageInfo(Path(f"/x/{name}"), size=size, mtime=mtime, sha256=sha or name,
                     width=w, height=h, dhash=dhash)


def test_threshold_zero_matches_only_identical_files():
    images = [info("a", 0b1, sha="same"), info("b", 0b1111, sha="same"), info("c", 0b1)]
    (group,) = find_duplicates(images, threshold=0)
    assert {i.path.name for i in [group.keep, *group.duplicates]} == {"a", "b"}


def test_threshold_groups_near_duplicates_transitively():
    images = [info("a", 0b0000), info("b", 0b0011), info("c", 0b1111), info("far", 2**64 - 1)]
    (group,) = find_duplicates(images, threshold=2)
    assert {i.path.name for i in [group.keep, *group.duplicates]} == {"a", "b", "c"}


def test_keep_best_prefers_resolution_over_file_size():
    small = info("small", 0, sha="s", w=10, h=10, size=9999)
    big = info("big", 0, sha="s", w=100, h=100, size=10)
    (group,) = find_duplicates([small, big])
    assert group.keep is big


def test_resized_and_reencoded_image_has_close_dhash(tmp_path, make_img):
    original = make_img(tmp_path / "orig.png", size=(400, 300), seed=1)
    Image.open(original).resize((200, 150)).convert("RGB").save(tmp_path / "small.jpg", quality=70)
    different = make_img(tmp_path / "other.png", seed=5)

    a, b, c = analyze(original), analyze(tmp_path / "small.jpg"), analyze(different)
    assert hamming(a.dhash, b.dhash) <= 5
    assert hamming(a.dhash, c.dhash) > 10


def test_heic_is_read_and_matches_its_jpeg_copy(tmp_path, make_img):
    src = make_img(tmp_path / "photo.png", size=(400, 300), seed=3)
    Image.open(src).save(tmp_path / "photo.heic")
    Image.open(src).convert("RGB").save(tmp_path / "photo.jpg", quality=80)

    heic, jpg = analyze(tmp_path / "photo.heic"), analyze(tmp_path / "photo.jpg")
    assert (heic.width, heic.height) == (400, 300)
    assert hamming(heic.dhash, jpg.dhash) <= 5
