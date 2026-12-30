from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

import pytest

from file_tools import (
    CATEGORY_ARCHIVES,
    CATEGORY_DOCUMENTS,
    CATEGORY_IMAGES,
    CATEGORY_OTHER,
    apply_plan,
    build_plan,
    categorize_file,
)


def touch(path: Path, content: str = "x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def set_mtime(path: Path, moment: datetime) -> None:
    timestamp = moment.timestamp()
    os.utime(path, (timestamp, timestamp))


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("screenshot.png", CATEGORY_IMAGES),
        ("photo.JPG", CATEGORY_IMAGES),
        ("anim.gif", CATEGORY_IMAGES),
        ("report.pdf", CATEGORY_DOCUMENTS),
        ("notes.MD", CATEGORY_DOCUMENTS),
        ("sheet.xlsx", CATEGORY_DOCUMENTS),
        ("backup.zip", CATEGORY_ARCHIVES),
        ("bundle.tar.gz", CATEGORY_ARCHIVES),
        ("archive.7Z", CATEGORY_ARCHIVES),
        ("script.py", CATEGORY_OTHER),
        ("README", CATEGORY_OTHER),
        ("data.unknown", CATEGORY_OTHER),
    ],
)
def test_categorize_file(filename, expected):
    assert categorize_file(filename) == expected


def test_build_plan_classifies_files_without_moving(tmp_path):
    files = {
        "截图 2026-12-30.png": "image",
        "photo.JPG": "photo",
        "report.pdf": "pdf",
        "notes.md": "md",
        "backup.tar.gz": "archive",
        "project.zip": "zip",
        "script.py": "code",
        "README": "readme",
    }
    for name, content in files.items():
        touch(tmp_path / name, content)
    touch(tmp_path / "子目录" / "keep.txt", "keep")
    touch(tmp_path / ".DS_Store", "hidden")
    touch(tmp_path / "movie.mp4.crdownload", "partial")
    touch(tmp_path / "ubuntu.iso.part", "partial")

    plan = build_plan(tmp_path)

    assert plan.root == tmp_path
    assert plan.by_month is False
    assert len(plan.ready) == len(files)
    assert plan.conflicts == ()

    targets = {move.source.name: move.target.as_posix() for move in plan.moves}
    assert targets["截图 2026-12-30.png"] == "截图图片/截图 2026-12-30.png"
    assert targets["photo.JPG"] == "截图图片/photo.JPG"
    assert targets["report.pdf"] == "文档/report.pdf"
    assert targets["notes.md"] == "文档/notes.md"
    assert targets["backup.tar.gz"] == "压缩包/backup.tar.gz"
    assert targets["project.zip"] == "压缩包/project.zip"
    assert targets["script.py"] == "其他/script.py"
    assert targets["README"] == "其他/README"
    assert set(targets) == set(files)

    # 只生成计划：源文件不动，也不创建任何分类目录。
    for name, content in files.items():
        assert (tmp_path / name).read_text(encoding="utf-8") == content
    assert not (tmp_path / "文档").exists()
    assert not (tmp_path / "截图图片").exists()
    assert (tmp_path / "子目录" / "keep.txt").read_text(encoding="utf-8") == "keep"


def test_build_plan_skips_symlinks(tmp_path):
    target = touch(tmp_path / "real.pdf", "real")
    link = tmp_path / "link.pdf"
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("当前系统不支持创建符号链接")

    plan = build_plan(tmp_path)

    names = {move.source.name for move in plan.moves}
    assert names == {"real.pdf"}


def test_build_plan_by_month_uses_modification_time(tmp_path):
    march = touch(tmp_path / "march.pdf", "march")
    december = touch(tmp_path / "december.png", "december")
    other = touch(tmp_path / "other.bin", "other")
    set_mtime(march, datetime(2026, 3, 15, 12, 0, tzinfo=timezone.utc))
    set_mtime(december, datetime(2025, 12, 15, 12, 0, tzinfo=timezone.utc))
    set_mtime(other, datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc))

    plan = build_plan(tmp_path, by_month=True)

    targets = {move.source.name: move.target.as_posix() for move in plan.moves}
    assert targets == {
        "march.pdf": "文档/2026-03/march.pdf",
        "december.png": "截图图片/2025-12/december.png",
        "other.bin": "其他/2026-01/other.bin",
    }
    months = {move.source.name: move.month for move in plan.moves}
    assert months == {
        "march.pdf": "2026-03",
        "december.png": "2025-12",
        "other.bin": "2026-01",
    }


def test_apply_plan_moves_files_and_creates_month_dirs(tmp_path):
    march = touch(tmp_path / "march.pdf", "march-content")
    december = touch(tmp_path / "december.png", "december-content")
    script = touch(tmp_path / "script.py", "print('hi')")
    keep = touch(tmp_path / "keep" / "note.txt", "keep")
    hidden = touch(tmp_path / ".DS_Store", "hidden")
    set_mtime(march, datetime(2026, 3, 15, 12, 0, tzinfo=timezone.utc))
    set_mtime(december, datetime(2025, 12, 15, 12, 0, tzinfo=timezone.utc))
    set_mtime(script, datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc))

    plan = build_plan(tmp_path, by_month=True)
    result = apply_plan(plan)

    assert len(result.moved) == 3
    assert result.skipped == ()
    assert result.failed == ()
    assert (
        tmp_path / "文档" / "2026-03" / "march.pdf"
    ).read_text(encoding="utf-8") == "march-content"
    assert (
        tmp_path / "截图图片" / "2025-12" / "december.png"
    ).read_text(encoding="utf-8") == "december-content"
    assert (
        tmp_path / "其他" / "2026-01" / "script.py"
    ).read_text(encoding="utf-8") == "print('hi')"
    assert not march.exists()
    assert not december.exists()
    assert not script.exists()
    assert keep.exists()
    assert hidden.exists()

    second_plan = build_plan(tmp_path, by_month=True)
    assert second_plan.moves == ()


def test_plan_marks_existing_target_as_conflict(tmp_path):
    source = touch(tmp_path / "report.pdf", "new")
    existing = touch(tmp_path / "文档" / "report.pdf", "old")

    plan = build_plan(tmp_path)

    assert plan.ready == ()
    assert len(plan.conflicts) == 1
    assert plan.conflicts[0].source.name == "report.pdf"
    assert plan.conflicts[0].target.as_posix() == "文档/report.pdf"
    assert existing.read_text(encoding="utf-8") == "old"
    assert source.read_text(encoding="utf-8") == "new"


def test_apply_skips_conflict_and_never_overwrites(tmp_path):
    source = touch(tmp_path / "report.pdf", "new")
    existing = touch(tmp_path / "文档" / "report.pdf", "old")
    photo = touch(tmp_path / "photo.png", "photo")

    plan = build_plan(tmp_path)
    result = apply_plan(plan)

    assert [outcome.move.source.name for outcome in result.moved] == ["photo.png"]
    assert len(result.skipped) == 1
    skipped = result.skipped[0]
    assert skipped.move.source.name == "report.pdf"
    assert "目标" in skipped.reason
    assert result.failed == ()
    assert existing.read_text(encoding="utf-8") == "old"
    assert source.read_text(encoding="utf-8") == "new"
    assert (
        tmp_path / "截图图片" / "photo.png"
    ).read_text(encoding="utf-8") == "photo"
    assert not photo.exists()


def test_apply_detects_conflict_created_after_plan(tmp_path):
    source = touch(tmp_path / "photo.png", "new")
    plan = build_plan(tmp_path)
    existing = touch(tmp_path / "截图图片" / "photo.png", "old")

    result = apply_plan(plan)

    assert result.moved == ()
    assert len(result.skipped) == 1
    assert result.skipped[0].reason == "目标已存在"
    assert existing.read_text(encoding="utf-8") == "old"
    assert source.read_text(encoding="utf-8") == "new"


def test_plan_marks_blocked_target_directory(tmp_path):
    source = touch(tmp_path / "report.pdf", "new")
    touch(tmp_path / "文档", "i am a file")

    plan = build_plan(tmp_path)

    by_source = {move.source.name: move for move in plan.moves}
    assert by_source["report.pdf"].conflict is True
    assert by_source["文档"].conflict is False
    assert by_source["文档"].target.as_posix() == "其他/文档"

    result = apply_plan(plan)

    assert len(result.skipped) == 1
    assert result.skipped[0].move.source.name == "report.pdf"
    assert source.read_text(encoding="utf-8") == "new"
    assert (tmp_path / "其他" / "文档").read_text(encoding="utf-8") == "i am a file"


def test_plan_does_not_follow_symlinked_category_directory(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    root = tmp_path / "downloads"
    root.mkdir()
    source = touch(root / "report.pdf", "new")
    try:
        (root / "文档").symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("当前系统不支持创建符号链接")

    plan = build_plan(root)

    assert len(plan.conflicts) == 1
    result = apply_plan(plan)
    assert len(result.skipped) == 1
    assert result.moved == ()
    assert source.read_text(encoding="utf-8") == "new"
    assert not (outside / "report.pdf").exists()


def test_apply_skips_source_removed_after_plan(tmp_path):
    source = touch(tmp_path / "photo.png", "photo")
    plan = build_plan(tmp_path)
    source.unlink()

    result = apply_plan(plan)

    assert result.moved == ()
    assert len(result.skipped) == 1
    assert result.skipped[0].reason == "源文件已不存在"


def test_build_plan_rejects_missing_and_non_directory(tmp_path):
    with pytest.raises(FileNotFoundError):
        build_plan(tmp_path / "missing")

    file_path = touch(tmp_path / "file.txt", "x")
    with pytest.raises(NotADirectoryError):
        build_plan(file_path)


def test_empty_folder_plan_and_apply(tmp_path):
    plan = build_plan(tmp_path)
    assert plan.moves == ()

    result = apply_plan(plan)
    assert result.outcomes == ()
