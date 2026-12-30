"""下载文件夹整理命令行小工具。"""

from .organizer import (
    ARCHIVE_EXTENSIONS,
    CATEGORIES,
    CATEGORY_ARCHIVES,
    CATEGORY_DOCUMENTS,
    CATEGORY_IMAGES,
    CATEGORY_OTHER,
    DOCUMENT_EXTENSIONS,
    IMAGE_EXTENSIONS,
    ApplyResult,
    MoveOutcome,
    Plan,
    PlannedMove,
    apply_plan,
    build_plan,
    categorize_file,
)

__all__ = [
    "ARCHIVE_EXTENSIONS",
    "CATEGORIES",
    "CATEGORY_ARCHIVES",
    "CATEGORY_DOCUMENTS",
    "CATEGORY_IMAGES",
    "CATEGORY_OTHER",
    "DOCUMENT_EXTENSIONS",
    "IMAGE_EXTENSIONS",
    "ApplyResult",
    "MoveOutcome",
    "Plan",
    "PlannedMove",
    "apply_plan",
    "build_plan",
    "categorize_file",
]

__version__ = "0.1.0"
