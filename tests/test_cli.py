"""CLI behaviour shared by all subcommands, exercised through `medup image`."""

import json
import shutil


def _library(tmp_path, make_img):
    lib = tmp_path / "lib"
    make_img(lib / "a.png", seed=1)
    shutil.copy(lib / "a.png", lib / "a_copy.png")
    make_img(lib / "unique.png", seed=7)
    return lib


def test_cli_reports_without_touching_files(tmp_path, make_img, cli):
    lib = _library(tmp_path, make_img)
    result = cli("image", lib, "--json")
    assert result.exit_code == 0
    report = json.loads(result.stdout)
    assert report["scanned"] == 3
    assert len(report["groups"]) == 1
    assert len(list(lib.iterdir())) == 3


def test_cli_scans_subdirectories_only_with_recursive(tmp_path, make_img, cli):
    lib = _library(tmp_path, make_img)
    (lib / "sub").mkdir()
    shutil.copy(lib / "unique.png", lib / "sub" / "unique.png")
    flat = json.loads(cli("image", lib, "--json").stdout)
    deep = json.loads(cli("image", lib, "--json", "-r").stdout)
    assert (flat["scanned"], len(flat["groups"])) == (3, 1)
    assert (deep["scanned"], len(deep["groups"])) == (4, 2)


def test_cli_delete(tmp_path, make_img, cli):
    lib = _library(tmp_path, make_img)
    assert cli("image", lib, "--delete", "--yes").exit_code == 0
    assert sorted(p.name for p in lib.iterdir()) == ["a.png", "unique.png"]


def test_cli_move_into_subdir_ignores_destination(tmp_path, make_img, cli):
    lib = _library(tmp_path, make_img)
    trash = lib / "dups"
    assert cli("image", lib, "--move", trash, "--yes").exit_code == 0
    assert [p.name for p in trash.iterdir()] == ["a_copy.png"]
    # Running again must not treat the moved file as a new duplicate.
    assert cli("image", lib, "--move", trash, "--yes").exit_code == 0
    assert [p.name for p in trash.iterdir()] == ["a_copy.png"]


def test_cli_confirmation(tmp_path, make_img, cli):
    lib = _library(tmp_path, make_img)
    assert cli("image", lib, "--delete", input="n\n").exit_code == 1
    assert len(list(lib.iterdir())) == 3
    assert cli("image", lib, "--delete", input="y\n").exit_code == 0
    assert len(list(lib.iterdir())) == 2


def test_cli_json_stays_clean_when_prompting(tmp_path, make_img, cli):
    lib = _library(tmp_path, make_img)
    result = cli("image", lib, "--json", "--delete", input="y\n")
    assert result.exit_code == 0
    json.loads(result.stdout)


def test_cli_skips_corrupt_files(tmp_path, make_img, cli):
    lib = _library(tmp_path, make_img)
    (lib / "broken.jpg").write_bytes(b"not an image")
    result = cli("image", lib)
    assert result.exit_code == 0
    assert "skipping" in result.stderr


def test_cli_rejects_bad_usage(tmp_path, make_img, cli):
    lib = _library(tmp_path, make_img)
    assert cli("image", lib, "--delete", "--move", tmp_path / "d").exit_code == 2
    assert cli("image", lib, "-t", "65").exit_code == 2
    assert cli("image", tmp_path / "missing").exit_code == 2


def test_cli_progress_goes_to_stderr_and_can_be_disabled(tmp_path, make_img, cli):
    lib = _library(tmp_path, make_img)
    (lib / "broken.jpg").write_bytes(b"not an image")

    shown = cli("image", lib, "--json")
    json.loads(shown.stdout)  # progress never pollutes stdout
    assert "Hashing 4 images" in shown.stderr
    assert "skipping" in shown.stderr

    quiet = cli("image", lib, "--json", "--no-progress")
    assert "Hashing" not in quiet.stderr
    assert "skipping" in quiet.stderr  # warnings are still reported


def test_subcommand_is_required(tmp_path, cli):
    result = cli(tmp_path)
    assert result.exit_code == 2
    assert "No such command" in result.output
