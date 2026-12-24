"""Read-only filename search within a caller-selected source folder."""
import argparse
from datetime import datetime
import os
from pathlib import Path
import stat


def linked(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def find(root, terms, since=None):
    keys = [s.strip().casefold() for s in terms if s.strip()]
    if not keys:
        raise ValueError("请输入至少一个文件名关键词")
    root = Path(root)
    info = root.lstat()
    if linked(info) or not stat.S_ISDIR(info.st_mode):
        raise ValueError("请选择普通文件夹")
    stack = [root]
    while stack:
        with os.scandir(stack.pop()) as entries:
            for entry in entries:
                info = entry.stat(follow_symlinks=False)
                if linked(info):
                    continue
                path = Path(entry.path)
                if stat.S_ISDIR(info.st_mode):
                    stack.append(path)
                elif stat.S_ISREG(info.st_mode) and any(k in entry.name.casefold() for k in keys):
                    date = datetime.fromtimestamp(info.st_mtime).date()
                    if since is None or date.year >= since:
                        yield date.isoformat(), path.relative_to(root).as_posix()


def main():
    parser = argparse.ArgumentParser(description="仅按文件名及修改时间查找候选图，不读图纸内容。")
    parser.add_argument("folder", type=Path, help="仅指定已获授权的原图子目录")
    parser.add_argument("terms", nargs="+", help="文件名关键词，任一匹配")
    parser.add_argument("--since", type=int, help="起始年份，含当年")
    args = parser.parse_args()
    try:
        matches = sorted(find(args.folder, args.terms, args.since))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print("按文件修改日期筛选，图内版本需另核。候选数", len(matches))
    for date, name in matches:
        print(date, name, sep="\t")


if __name__ == "__main__":
    main()
