"""file-tools 命令行入口。"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from .organizer import (
    CATEGORIES,
    ApplyResult,
    MoveOutcome,
    Plan,
    PlannedMove,
    apply_plan,
    build_plan,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="file-tools",
        description=(
            "整理下载文件夹：按截图图片、文档、压缩包、其他分类，可选按月份归档。"
            "默认只预览，加 --apply 才真正移动。"
        ),
    )
    parser.add_argument(
        "folder",
        help="要整理的文件夹路径（只处理该文件夹第一层的普通文件）",
    )
    parser.add_argument(
        "-m",
        "--by-month",
        action="store_true",
        help="按文件修改时间分到 YYYY-MM 子文件夹",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="真正执行移动；不加此参数时只打印整理计划",
    )
    return parser


def _format_move(move: PlannedMove) -> str:
    return f"  [{move.category}] {move.source.as_posix()} -> {move.target.as_posix()}"


def _sorted_moves(moves: tuple[PlannedMove, ...]) -> list[PlannedMove]:
    order = {category: index for index, category in enumerate(CATEGORIES)}
    return sorted(moves, key=lambda move: (order[move.category], move.source.name))


def _sorted_outcomes(outcomes: tuple[MoveOutcome, ...]) -> list[MoveOutcome]:
    order = {category: index for index, category in enumerate(CATEGORIES)}
    return sorted(
        outcomes,
        key=lambda outcome: (
            order[outcome.move.category],
            outcome.move.source.name,
        ),
    )


def format_plan(plan: Plan) -> str:
    """把整理计划格式化为预览文本。"""
    lines = [
        "整理计划（预览模式，不会移动任何文件）",
        f"目标文件夹：{plan.root}",
        f"按月份分：{'是（按文件修改时间，格式 YYYY-MM）' if plan.by_month else '否'}",
        "",
    ]

    ready = _sorted_moves(plan.ready)
    lines.append(f"将移动（{len(ready)} 个）：")
    if ready:
        lines.extend(_format_move(move) for move in ready)
    else:
        lines.append("  没有需要移动的文件。")

    conflicts = _sorted_moves(plan.conflicts)
    if conflicts:
        lines.append("")
        lines.append(f"将跳过（{len(conflicts)} 个，目标路径已存在或被占用）：")
        lines.extend(_format_move(move) for move in conflicts)

    lines.append("")
    counts = {
        category: sum(1 for move in ready if move.category == category)
        for category in CATEGORIES
    }
    lines.append(
        "分类汇总（将移动）："
        + "，".join(f"{category} {counts[category]} 个" for category in CATEGORIES)
    )
    if conflicts:
        lines.append(f"另有 {len(conflicts)} 个文件因目标冲突将跳过。")
    lines.append("提示：确认无误后加 --apply 执行移动。")
    return "\n".join(lines)


def format_apply_result(result: ApplyResult) -> str:
    """把实际执行结果格式化为终端文本。"""
    lines = ["整理结果", f"已移动（{len(result.moved)} 个）："]
    if result.moved:
        lines.extend(_format_move(outcome.move) for outcome in _sorted_outcomes(result.moved))
    else:
        lines.append("  无。")

    if result.skipped:
        lines.append("")
        lines.append(f"已跳过（{len(result.skipped)} 个）：")
        for outcome in _sorted_outcomes(result.skipped):
            lines.append(f"{_format_move(outcome.move)}（{outcome.reason}）")

    if result.failed:
        lines.append("")
        lines.append(f"失败（{len(result.failed)} 个）：")
        for outcome in _sorted_outcomes(result.failed):
            lines.append(f"{_format_move(outcome.move)}（{outcome.reason}）")

    lines.append("")
    lines.append(
        f"完成：移动 {len(result.moved)} 个，跳过 {len(result.skipped)} 个，"
        f"失败 {len(result.failed)} 个。"
    )
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        plan = build_plan(args.folder, by_month=args.by_month)
    except FileNotFoundError:
        print(f"错误：文件夹不存在：{args.folder}", file=sys.stderr)
        return 1
    except NotADirectoryError:
        print(f"错误：路径不是文件夹：{args.folder}", file=sys.stderr)
        return 1
    except PermissionError:
        print(f"错误：没有权限读取文件夹：{args.folder}", file=sys.stderr)
        return 1
    except OSError as exc:
        reason = exc.strerror or str(exc)
        print(f"错误：无法读取文件夹 {args.folder}：{reason}", file=sys.stderr)
        return 1

    if not args.apply:
        print(format_plan(plan))
        return 0

    result = apply_plan(plan)
    print(format_apply_result(result))
    return 1 if result.failed else 0
