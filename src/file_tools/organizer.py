"""文件夹整理的核心逻辑：生成计划、预览目标、安全移动文件。"""

from __future__ import annotations

import errno
import os
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

CATEGORY_IMAGES = "截图图片"
CATEGORY_DOCUMENTS = "文档"
CATEGORY_ARCHIVES = "压缩包"
CATEGORY_OTHER = "其他"
CATEGORIES: tuple[str, ...] = (
    CATEGORY_IMAGES,
    CATEGORY_DOCUMENTS,
    CATEGORY_ARCHIVES,
    CATEGORY_OTHER,
)

IMAGE_EXTENSIONS = frozenset(
    {
        ".png", ".jpg", ".jpeg", ".jfif", ".gif", ".webp", ".bmp",
        ".tif", ".tiff", ".heic", ".heif", ".svg", ".ico", ".avif",
    }
)
DOCUMENT_EXTENSIONS = frozenset(
    {
        ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
        ".txt", ".md", ".markdown", ".rtf", ".odt", ".ods", ".odp",
        ".csv", ".tsv", ".epub", ".mobi", ".pages", ".numbers", ".key",
        ".wps", ".et", ".dps",
    }
)
ARCHIVE_EXTENSIONS = frozenset(
    {
        ".zip", ".rar", ".7z", ".tar", ".gz", ".tgz", ".bz2", ".tbz2",
        ".xz", ".txz", ".zst", ".lz4", ".cab",
    }
)
IN_PROGRESS_SUFFIXES = (".crdownload", ".part", ".download")

_LINK_FALLBACK_ERRNOS = {
    errno.EPERM,
    errno.EOPNOTSUPP,
    errno.EXDEV,
    getattr(errno, "ENOTSUP", errno.EOPNOTSUPP),
    getattr(errno, "ENOSYS", errno.EOPNOTSUPP),
}

MoveStatus = Literal["moved", "skipped", "failed"]


@dataclass(frozen=True)
class PlannedMove:
    """一条移动计划；source 和 target 都是相对于 root 的路径。"""

    source: Path
    target: Path
    category: str
    month: str | None
    conflict: bool = False


@dataclass(frozen=True)
class Plan:
    root: Path
    by_month: bool
    moves: tuple[PlannedMove, ...]

    @property
    def ready(self) -> tuple[PlannedMove, ...]:
        return tuple(move for move in self.moves if not move.conflict)

    @property
    def conflicts(self) -> tuple[PlannedMove, ...]:
        return tuple(move for move in self.moves if move.conflict)


@dataclass(frozen=True)
class MoveOutcome:
    move: PlannedMove
    status: MoveStatus
    reason: str = ""


@dataclass(frozen=True)
class ApplyResult:
    outcomes: tuple[MoveOutcome, ...]

    def _with_status(self, status: MoveStatus) -> tuple[MoveOutcome, ...]:
        return tuple(outcome for outcome in self.outcomes if outcome.status == status)

    @property
    def moved(self) -> tuple[MoveOutcome, ...]:
        return self._with_status("moved")

    @property
    def skipped(self) -> tuple[MoveOutcome, ...]:
        return self._with_status("skipped")

    @property
    def failed(self) -> tuple[MoveOutcome, ...]:
        return self._with_status("failed")


def categorize_file(filename: str) -> str:
    """按扩展名（不区分大小写）把文件名归入四个分类之一。"""
    suffix = Path(filename).suffix.lower()
    if suffix in IMAGE_EXTENSIONS:
        return CATEGORY_IMAGES
    if suffix in DOCUMENT_EXTENSIONS:
        return CATEGORY_DOCUMENTS
    if suffix in ARCHIVE_EXTENSIONS:
        return CATEGORY_ARCHIVES
    return CATEGORY_OTHER


def _target_blocked(root: Path, target: Path) -> bool:
    """目标文件已存在，或目标路径上的某一级目录被文件/符号链接占用。"""
    current = root
    for part in target.parts[:-1]:
        current = current / part
        if os.path.lexists(current) and (current.is_symlink() or not current.is_dir()):
            return True
    return os.path.lexists(root / target)


def build_plan(folder: str | Path, *, by_month: bool = False) -> Plan:
    """扫描文件夹第一层的普通文件并生成整理计划，不修改文件系统。"""
    root = Path(folder).expanduser()
    if not root.exists():
        raise FileNotFoundError(errno.ENOENT, "文件夹不存在", str(root))
    if not root.is_dir():
        raise NotADirectoryError(errno.ENOTDIR, "路径不是文件夹", str(root))

    with os.scandir(root) as iterator:
        entries = sorted(iterator, key=lambda entry: entry.name)

    moves: list[PlannedMove] = []
    for entry in entries:
        name = entry.name
        if name.startswith(".") or name.lower().endswith(IN_PROGRESS_SUFFIXES):
            continue
        if entry.is_symlink() or not entry.is_file(follow_symlinks=False):
            continue

        category = categorize_file(name)
        month: str | None = None
        if by_month:
            try:
                modified_at = entry.stat(follow_symlinks=False).st_mtime
            except FileNotFoundError:
                continue
            month = datetime.fromtimestamp(modified_at).strftime("%Y-%m")

        target_parts = [category]
        if month is not None:
            target_parts.append(month)
        target_parts.append(name)
        target = Path(*target_parts)

        moves.append(
            PlannedMove(
                source=Path(name),
                target=target,
                category=category,
                month=month,
                conflict=_target_blocked(root, target),
            )
        )

    return Plan(root=root, by_month=by_month, moves=tuple(moves))


def _ensure_parent_dirs(root: Path, parent: Path) -> None:
    """逐级创建目标父目录；遇到同名文件或符号链接时拒绝继续。"""
    current = root
    for part in parent.parts:
        current = current / part
        try:
            current.mkdir()
        except FileExistsError:
            if current.is_symlink() or not current.is_dir():
                raise


def _move_without_overwrite(source: Path, target: Path) -> None:
    """把 source 移到 target，目标存在时绝不覆盖。

    优先使用硬链接再删除源文件的方式，让“检查目标不存在并创建”在文件系统层面
    保持原子性；遇到不支持硬链接的文件系统时，退回到再次检查后的 shutil.move。
    """
    try:
        os.link(source, target)
    except FileExistsError:
        raise
    except OSError as exc:
        if exc.errno not in _LINK_FALLBACK_ERRNOS:
            raise
        if os.path.lexists(target):
            raise FileExistsError(errno.EEXIST, os.strerror(errno.EEXIST), str(target)) from exc
        shutil.move(str(source), str(target))
        return

    try:
        source.unlink()
    except OSError:
        try:
            target.unlink()
        except OSError:
            pass
        raise


def apply_plan(plan: Plan) -> ApplyResult:
    """执行计划：移动可移动的文件，跳过冲突和已消失的源文件。"""
    outcomes: list[MoveOutcome] = []

    for move in plan.moves:
        if move.conflict:
            outcomes.append(MoveOutcome(move, "skipped", "目标路径已存在或被占用"))
            continue

        source = plan.root / move.source
        target = plan.root / move.target

        if not os.path.lexists(source):
            outcomes.append(MoveOutcome(move, "skipped", "源文件已不存在"))
            continue
        if source.is_symlink() or not source.is_file():
            outcomes.append(MoveOutcome(move, "skipped", "源文件类型已变化"))
            continue

        try:
            _ensure_parent_dirs(plan.root, move.target.parent)
        except FileExistsError:
            outcomes.append(MoveOutcome(move, "skipped", "目标目录被同名文件占用"))
            continue
        except OSError as exc:
            outcomes.append(MoveOutcome(move, "failed", exc.strerror or str(exc)))
            continue

        try:
            _move_without_overwrite(source, target)
        except FileExistsError:
            outcomes.append(MoveOutcome(move, "skipped", "目标已存在"))
        except OSError as exc:
            outcomes.append(MoveOutcome(move, "failed", exc.strerror or str(exc)))
        else:
            outcomes.append(MoveOutcome(move, "moved"))

    return ApplyResult(outcomes=tuple(outcomes))
