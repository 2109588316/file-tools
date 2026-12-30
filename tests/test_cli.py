from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

from file_tools import ApplyResult, MoveOutcome, build_plan
from file_tools import cli as cli_module
from file_tools.cli import main

ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "src"


def touch(path: Path, content: str = "x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def set_mtime(path: Path, moment: datetime) -> None:
    timestamp = moment.timestamp()
    os.utime(path, (timestamp, timestamp))


def run_module(*args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONPATH"] = os.pathsep.join(
        part for part in (str(SRC_DIR), env.get("PYTHONPATH", "")) if part
    )
    return subprocess.run(
        [sys.executable, "-m", "file_tools", *args],
        text=True,
        encoding="utf-8",
        capture_output=True,
        cwd=ROOT,
        env=env,
        check=False,
        stdin=subprocess.DEVNULL,
    )


def test_module_entrypoint_preview_then_apply(tmp_path):
    touch(tmp_path / "report.pdf", "report")
    touch(tmp_path / "photo.png", "photo")

    preview = run_module(str(tmp_path))
    assert preview.returncode == 0
    assert preview.stderr == ""
    assert "预览模式" in preview.stdout
    assert (tmp_path / "report.pdf").exists()
    assert not (tmp_path / "文档").exists()

    applied = run_module(str(tmp_path), "--apply")
    assert applied.returncode == 0
    assert applied.stderr == ""
    assert "完成：移动 2 个，跳过 0 个，失败 0 个。" in applied.stdout
    assert (tmp_path / "文档" / "report.pdf").read_text(encoding="utf-8") == "report"
    assert (
        tmp_path / "截图图片" / "photo.png"
    ).read_text(encoding="utf-8") == "photo"
    assert not (tmp_path / "report.pdf").exists()


def test_preview_is_default_and_supports_by_month(tmp_path, capsys):
    report = touch(tmp_path / "report.pdf", "report")
    photo = touch(tmp_path / "photo.png", "photo")
    script = touch(tmp_path / "script.py", "code")
    set_mtime(report, datetime(2026, 3, 15, 12, 0, tzinfo=timezone.utc))
    set_mtime(photo, datetime(2025, 12, 15, 12, 0, tzinfo=timezone.utc))
    set_mtime(script, datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc))

    exit_code = main([str(tmp_path), "--by-month"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    out = captured.out
    assert "整理计划（预览模式，不会移动任何文件）" in out
    assert "按月份分：是（按文件修改时间，格式 YYYY-MM）" in out
    assert "将移动（3 个）：" in out
    assert "[文档] report.pdf -> 文档/2026-03/report.pdf" in out
    assert "[截图图片] photo.png -> 截图图片/2025-12/photo.png" in out
    assert "[其他] script.py -> 其他/2026-01/script.py" in out
    assert "分类汇总（将移动）：截图图片 1 个，文档 1 个，压缩包 0 个，其他 1 个" in out
    assert "提示：确认无误后加 --apply 执行移动。" in out

    for path in (report, photo, script):
        assert path.exists()
    assert not (tmp_path / "文档").exists()
    assert not (tmp_path / "截图图片").exists()


def test_apply_moves_files_with_by_month(tmp_path, capsys):
    report = touch(tmp_path / "report.pdf", "report")
    set_mtime(report, datetime(2026, 3, 15, 12, 0, tzinfo=timezone.utc))

    exit_code = main([str(tmp_path), "--by-month", "--apply"])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert captured.err == ""
    assert "整理结果" in captured.out
    assert "已移动（1 个）：" in captured.out
    assert "[文档] report.pdf -> 文档/2026-03/report.pdf" in captured.out
    assert "完成：移动 1 个，跳过 0 个，失败 0 个。" in captured.out
    assert (
        tmp_path / "文档" / "2026-03" / "report.pdf"
    ).read_text(encoding="utf-8") == "report"
    assert not report.exists()


def test_conflict_is_reported_and_not_overwritten(tmp_path, capsys):
    source = touch(tmp_path / "report.pdf", "new")
    existing = touch(tmp_path / "文档" / "report.pdf", "old")
    touch(tmp_path / "photo.png", "photo")

    assert main([str(tmp_path)]) == 0
    preview = capsys.readouterr()
    assert preview.err == ""
    assert "将移动（1 个）：" in preview.out
    assert "将跳过（1 个，目标路径已存在或被占用）：" in preview.out
    assert "[文档] report.pdf -> 文档/report.pdf" in preview.out
    assert "另有 1 个文件因目标冲突将跳过。" in preview.out
    assert source.exists()
    assert existing.exists()

    assert main([str(tmp_path), "--apply"]) == 0
    applied = capsys.readouterr()
    assert applied.err == ""
    assert "已移动（1 个）：" in applied.out
    assert "[截图图片] photo.png -> 截图图片/photo.png" in applied.out
    assert "已跳过（1 个）：" in applied.out
    assert (
        "[文档] report.pdf -> 文档/report.pdf（目标路径已存在或被占用）"
        in applied.out
    )
    assert "完成：移动 1 个，跳过 1 个，失败 0 个。" in applied.out
    assert existing.read_text(encoding="utf-8") == "old"
    assert source.read_text(encoding="utf-8") == "new"


def test_empty_folder_preview_and_apply(tmp_path, capsys):
    assert main([str(tmp_path)]) == 0
    preview = capsys.readouterr()
    assert preview.err == ""
    assert "将移动（0 个）：" in preview.out
    assert "没有需要移动的文件。" in preview.out
    assert "分类汇总（将移动）：截图图片 0 个，文档 0 个，压缩包 0 个，其他 0 个" in preview.out

    assert main([str(tmp_path), "--apply"]) == 0
    applied = capsys.readouterr()
    assert applied.err == ""
    assert "已移动（0 个）：" in applied.out
    assert "完成：移动 0 个，跳过 0 个，失败 0 个。" in applied.out


def test_missing_folder(tmp_path, capsys):
    exit_code = main([str(tmp_path / "missing")])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert captured.out == ""
    assert "文件夹不存在" in captured.err


def test_path_is_not_folder(tmp_path, capsys):
    file_path = touch(tmp_path / "file.txt", "x")

    exit_code = main([str(file_path)])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert captured.out == ""
    assert "路径不是文件夹" in captured.err


def test_apply_returns_1_when_a_move_fails(tmp_path, monkeypatch, capsys):
    touch(tmp_path / "photo.png", "photo")
    plan = build_plan(tmp_path)
    failed = MoveOutcome(plan.moves[0], "failed", "磁盘错误")
    monkeypatch.setattr(
        cli_module,
        "apply_plan",
        lambda _plan: ApplyResult(outcomes=(failed,)),
    )

    exit_code = main([str(tmp_path), "--apply"])
    captured = capsys.readouterr()

    assert exit_code == 1
    assert "失败（1 个）：" in captured.out
    assert "磁盘错误" in captured.out
    assert "完成：移动 0 个，跳过 0 个，失败 1 个。" in captured.out


def test_help(capsys):
    with pytest.raises(SystemExit) as exc_info:
        main(["--help"])

    captured = capsys.readouterr()
    assert exc_info.value.code == 0
    assert "usage: file-tools" in captured.out
    assert "--apply" in captured.out
    assert "--by-month" in captured.out
