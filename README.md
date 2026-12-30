# file-tools

一个下载文件夹整理命令行小工具：先预览整理计划，确认后加 `--apply` 才真正移动文件。文件按“截图图片、文档、压缩包、其他”分类，可选按文件修改时间再分到 `YYYY-MM` 子文件夹；目标重名时跳过，不覆盖已有文件。

## 特性

- **默认只预览**：不加 `--apply` 时只打印准备怎么分，不移动任何文件，也不创建目录。
- **四个分类**：截图图片、文档、压缩包、其他。
- **可选按月份归档**：`-m/--by-month` 按文件修改时间分到 `分类/YYYY-MM/文件名`。
- **重名不覆盖**：预览时发现目标已存在会标为跳过；执行时再次检查，即使目标是在预览之后才出现的，也会跳过。
- **安全边界**：只处理给定文件夹第一层的普通文件，不递归子目录，不处理符号链接、隐藏文件和未完成下载。
- **零第三方运行时依赖**：只需要 Python 3.10 或更高版本。

## 整理规则

### 分类与目标目录

| 分类 | 不加 `--by-month` | 加 `--by-month` | 常见扩展名（不区分大小写） |
| --- | --- | --- | --- |
| 截图图片 | `截图图片/文件名` | `截图图片/YYYY-MM/文件名` | `.png` `.jpg` `.jpeg` `.jfif` `.gif` `.webp` `.bmp` `.tif` `.tiff` `.heic` `.heif` `.svg` `.ico` `.avif` |
| 文档 | `文档/文件名` | `文档/YYYY-MM/文件名` | `.pdf` `.doc` `.docx` `.xls` `.xlsx` `.ppt` `.pptx` `.txt` `.md` `.markdown` `.rtf` `.odt` `.ods` `.odp` `.csv` `.tsv` `.epub` `.mobi` `.pages` `.numbers` `.key` `.wps` `.et` `.dps` |
| 压缩包 | `压缩包/文件名` | `压缩包/YYYY-MM/文件名` | `.zip` `.rar` `.7z` `.tar` `.gz` `.tgz` `.bz2` `.tbz2` `.xz` `.txz` `.zst` `.lz4` `.cab` |
| 其他 | `其他/文件名` | `其他/YYYY-MM/文件名` | 不在上面列表里的普通文件（包括无扩展名或未知扩展名） |

补充说明：

- “截图图片”按图片扩展名识别，截图和普通图片都归入这一类，不依赖文件名。
- 分类只按最后一个扩展名判断，例如 `backup.tar.gz` 按 `.gz` 归入“压缩包”。
- 月份取文件修改时间（mtime）的本地时间，格式为 `YYYY-MM`；不加 `--by-month` 时直接放在分类目录下。

### 处理范围与安全规则

- 只扫描目标文件夹第一层的普通文件。已有子目录（包括之前生成的 `截图图片/`、`文档/` 等）不会被递归处理。
- 跳过符号链接、以 `.` 开头的隐藏文件，以及后缀为 `.crdownload`、`.part`、`.download` 的未完成下载。
- 目标路径已存在，或目标路径上的目录被同名文件/符号链接占用时，该文件会被跳过，不会覆盖或写入其他位置。
- 执行移动时，如果源文件在生成计划后消失或类型发生变化，也会跳过并在结果中说明。
- 工具只做移动，不会删除已有文件，也不会自动重命名文件。
- 退出码：预览成功或执行完成（即使有冲突跳过）返回 `0`；文件夹无效、无法读取或有文件移动失败返回 `1`。

## 安装

需要 Python 3.10 或更高版本。

```bash
git clone https://github.com/2109588316/file-tools.git
cd file-tools

python3 -m venv .venv
source .venv/bin/activate  # Windows 使用 .venv\Scripts\activate

python -m pip install -e .
```

安装完成后可以直接使用 `file-tools` 命令，也可以用 `python -m file_tools`。如果只想安装而不改动源码，把 `python -m pip install -e .` 换成 `python -m pip install .` 即可。

## 使用方法

```bash
file-tools ~/Downloads                    # 只预览，不移动
file-tools ~/Downloads --by-month         # 预览，并按修改月份归档
file-tools ~/Downloads --apply            # 确认后真正移动
file-tools ~/Downloads --by-month --apply # 按月份归档并真正移动
```

### 命令行选项

| 参数 | 说明 |
| --- | --- |
| `FOLDER` | 要整理的文件夹路径，必填。 |
| `-m`, `--by-month` | 按文件修改时间分到 `YYYY-MM` 子文件夹。 |
| `--apply` | 真正执行移动；不加此参数时只打印整理计划。 |
| `-h`, `--help` | 显示帮助信息。 |

## 真实例子

下面的例子完全在临时目录中运行，不会碰真实的下载文件夹，命令可以直接复制执行。先准备一个临时目录，里面放几张图片、文档、压缩包、其他文件，并故意在 `文档/2026-12/项目周报.pdf` 放一个同名文件来测试“不覆盖”：

```bash
export DEMO=$(mktemp -d)
python3 - <<'PY'
import os
from datetime import datetime
from pathlib import Path

root = Path(os.environ["DEMO"])
files = {
    "截屏 2026-12-30.png": datetime(2026, 12, 30, 12, 0),
    "旅行照片.jpg": datetime(2026, 11, 5, 12, 0),
    "项目周报.pdf": datetime(2026, 12, 28, 12, 0),
    "读书笔记.md": datetime(2026, 11, 20, 12, 0),
    "素材备份.zip": datetime(2026, 12, 1, 12, 0),
    "安装包.tar.gz": datetime(2026, 10, 15, 12, 0),
    "录屏.mp4": datetime(2026, 12, 12, 12, 0),
}
for name, moment in files.items():
    path = root / name
    path.write_text("示例内容", encoding="utf-8")
    timestamp = moment.timestamp()
    os.utime(path, (timestamp, timestamp))

existing = root / "文档" / "2026-12" / "项目周报.pdf"
existing.parent.mkdir(parents=True)
existing.write_text("旧版本，不能被覆盖", encoding="utf-8")
PY
```

### 第一步：先预览

```bash
file-tools "$DEMO" --by-month
```

输出（`目标文件夹` 的临时路径会因机器而异）：

```text
整理计划（预览模式，不会移动任何文件）
目标文件夹：/tmp/file-tools-demo.MzBsSH
按月份分：是（按文件修改时间，格式 YYYY-MM）

将移动（6 个）：
  [截图图片] 截屏 2026-12-30.png -> 截图图片/2026-12/截屏 2026-12-30.png
  [截图图片] 旅行照片.jpg -> 截图图片/2026-11/旅行照片.jpg
  [文档] 读书笔记.md -> 文档/2026-11/读书笔记.md
  [压缩包] 安装包.tar.gz -> 压缩包/2026-10/安装包.tar.gz
  [压缩包] 素材备份.zip -> 压缩包/2026-12/素材备份.zip
  [其他] 录屏.mp4 -> 其他/2026-12/录屏.mp4

将跳过（1 个，目标路径已存在或被占用）：
  [文档] 项目周报.pdf -> 文档/2026-12/项目周报.pdf

分类汇总（将移动）：截图图片 2 个，文档 1 个，压缩包 2 个，其他 1 个
另有 1 个文件因目标冲突将跳过。
提示：确认无误后加 --apply 执行移动。
```

预览结束后，所有待移动文件都还在原位，也没有新建任何分类目录（示例里的 `文档/2026-12/` 是提前创建用来模拟重名的）。

### 第二步：确认后执行移动

```bash
file-tools "$DEMO" --by-month --apply
```

输出：

```text
整理结果
已移动（6 个）：
  [截图图片] 截屏 2026-12-30.png -> 截图图片/2026-12/截屏 2026-12-30.png
  [截图图片] 旅行照片.jpg -> 截图图片/2026-11/旅行照片.jpg
  [文档] 读书笔记.md -> 文档/2026-11/读书笔记.md
  [压缩包] 安装包.tar.gz -> 压缩包/2026-10/安装包.tar.gz
  [压缩包] 素材备份.zip -> 压缩包/2026-12/素材备份.zip
  [其他] 录屏.mp4 -> 其他/2026-12/录屏.mp4

已跳过（1 个）：
  [文档] 项目周报.pdf -> 文档/2026-12/项目周报.pdf（目标路径已存在或被占用）

完成：移动 6 个，跳过 1 个，失败 0 个。
```

检查冲突文件：

```bash
cat "$DEMO/文档/2026-12/项目周报.pdf"
# 旧版本，不能被覆盖

test -f "$DEMO/项目周报.pdf" && echo "源文件仍在原位"
# 源文件仍在原位
```

最终目录结构：

```text
$DEMO/
├── 其他/
│   └── 2026-12/
│       └── 录屏.mp4
├── 压缩包/
│   ├── 2026-10/
│   │   └── 安装包.tar.gz
│   └── 2026-12/
│       └── 素材备份.zip
├── 截图图片/
│   ├── 2026-11/
│   │   └── 旅行照片.jpg
│   └── 2026-12/
│       └── 截屏 2026-12-30.png
├── 文档/
│   ├── 2026-11/
│   │   └── 读书笔记.md
│   └── 2026-12/
│       └── 项目周报.pdf   # 原有文件，未被覆盖
└── 项目周报.pdf           # 冲突的源文件，保持原位
```

## 开发与测试

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
pytest
```

测试全部使用临时目录，不会读写真实下载文件夹，覆盖分类识别、默认预览不落盘、按修改时间分月、实际移动、目标冲突跳过（包括预览后才出现的冲突、目标目录被同名文件或符号链接占用）、符号链接/隐藏文件/未完成下载跳过、缺失文件夹与非法路径、CLI 输出和退出码。当前测试结果：`33 passed`。

## 项目结构

```text
file-tools/
├── src/file_tools/
│   ├── __init__.py        # 包导出
│   ├── __main__.py        # python -m file_tools 入口
│   ├── cli.py             # 命令行参数、预览/执行结果格式化
│   └── organizer.py       # 分类规则、计划生成、安全移动
├── tests/
│   ├── test_cli.py
│   └── test_organizer.py
├── pyproject.toml
└── README.md
```
