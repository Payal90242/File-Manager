from __future__ import annotations

import fnmatch
import os
import shutil
from datetime import datetime
from pathlib import Path

CATEGORY_MAP: dict[str, set[str]] = {
    "Documents": {
        ".pdf", ".doc", ".docx", ".txt", ".rtf", ".odt",
        ".xls", ".xlsx", ".csv", ".ppt", ".pptx", ".md",
    },
    "Images": {
        ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp",
        ".svg", ".tiff", ".ico", ".heic",
    },
    "Videos": {
        ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv",
        ".webm", ".m4v",
    },
    "Archives": {
        ".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".rar",
    },
}

EXT_TO_CATEGORY: dict[str, str] = {
    ext: category
    for category, extensions in CATEGORY_MAP.items()
    for ext in extensions
}


def resolve_destination(dest_dir: Path, filename: str) -> Path:
    """Return a non-colliding path inside dest_dir."""
    candidate = dest_dir / filename
    if not candidate.exists():
        return candidate

    stem = Path(filename).stem
    suffix = Path(filename).suffix
    counter = 1
    while True:
        candidate = dest_dir / f"{stem}_{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def confirm(prompt: str) -> bool:
    """Ask the user for explicit confirmation before risky operations."""
    answer = input(f"{prompt} [y/N]: ").strip().lower()
    return answer in {"y", "yes"}


def format_size(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return f"{num_bytes} B"


def organize_directory(target_dir: Path, dry_run: bool = False) -> None:
    """Sort top-level files into Documents, Images, Videos, Archives, or Others."""
    if not target_dir.is_dir():
        raise NotADirectoryError(f"Not a valid directory: {target_dir}")

    planned: list[tuple[Path, Path]] = []
    for entry in os.scandir(target_dir):
        if not entry.is_file(follow_symlinks=False):
            continue
        src = Path(entry.path)
        category = EXT_TO_CATEGORY.get(src.suffix.lower(), "Others")
        dest_folder = target_dir / category
        dest = resolve_destination(dest_folder, src.name)
        planned.append((src, dest))

    if not planned:
        print("No loose files found to organize.")
        return

    for src, dest in planned:
        print(f"  {src.name} -> {dest.parent.name}/{dest.name}")

    if dry_run:
        print(f"Dry run complete: {len(planned)} file(s) previewed.")
        return

    if not confirm(f"Move {len(planned)} file(s) into category folders?"):
        print("Cancelled.")
        return

    for src, dest in planned:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dest))
    print(f"Organized {len(planned)} file(s).")


def create_file(path: Path, content: str = "") -> None:
    """Create a new file safely without overwriting an existing one."""
    if path.exists():
        print(f"Refused: '{path}' already exists.")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    print(f"Created: {path}")


def rename_item(src: Path, new_name: str) -> None:
    """Rename a file or directory within its current parent folder."""
    if not src.exists():
        print(f"Not found: {src}")
        return
    if "/" in new_name or "\\" in new_name:
        print("New name must not contain path separators.")
        return
    dest = src.with_name(new_name)
    if dest.exists():
        print(f"Refused: '{dest}' already exists.")
        return
    if not confirm(f"Rename '{src.name}' -> '{dest.name}'?"):
        print("Cancelled.")
        return
    src.rename(dest)
    print(f"Renamed to: {dest}")


def batch_transfer(sources: list[Path], dest_dir: Path, move: bool) -> None:
    """Batch move or copy files/folders into dest_dir with confirmation."""
    valid = [p for p in sources if p.exists()]
    missing = [p for p in sources if not p.exists()]
    for m in missing:
        print(f"Skipping missing path: {m}")
    if not valid:
        print("No valid items to transfer.")
        return

    action = "Move" if move else "Copy"
    print(f"{action} target directory: {dest_dir}")
    for item in valid:
        print(f"  - {item}")

    if not confirm(f"{action} {len(valid)} item(s)?"):
        print("Cancelled.")
        return

    dest_dir.mkdir(parents=True, exist_ok=True)
    for item in valid:
        dest = resolve_destination(dest_dir, item.name)
        if move:
            shutil.move(str(item), str(dest))
        elif item.is_dir():
            shutil.copytree(item, dest)
        else:
            shutil.copy2(item, dest)
    print(f"{action} completed for {len(valid)} item(s).")


def delete_items(targets: list[Path]) -> None:
    """Delete files or directories after explicit confirmation."""
    valid = [p for p in targets if p.exists()]
    if not valid:
        print("No matching items found to delete.")
        return

    print("Items marked for PERMANENT deletion:")
    for item in valid:
        kind = "DIR " if item.is_dir() else "FILE"
        print(f"  [{kind}] {item}")

    if not confirm(f"Permanently delete {len(valid)} item(s)?"):
        print("Cancelled.")
        return

    for item in valid:
        if item.is_dir() and not item.is_symlink():
            shutil.rmtree(item)
        else:
            item.unlink()
    print(f"Deleted {len(valid)} item(s).")


def search_files(
    root: Path,
    pattern: str = "*",
    sort_by: str = "name",
    descending: bool = False,
) -> list[tuple[Path, int, float, str]]:
    """Recursively match filenames with wildcards and sort by size, mtime, or ext."""
    pattern_lc = pattern.lower()
    matches: list[tuple[Path, int, float, str]] = []
    stack = [root]

    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    if entry.is_dir(follow_symlinks=False):
                        stack.append(Path(entry.path))
                    elif entry.is_file(follow_symlinks=False):
                        if fnmatch.fnmatchcase(entry.name.lower(), pattern_lc):
                            stat = entry.stat(follow_symlinks=False)
                            ext = Path(entry.name).suffix.lower()
                            matches.append(
                                (Path(entry.path), stat.st_size, stat.st_mtime, ext)
                            )
        except PermissionError:
            continue

    key_map = {
        "name": lambda row: row[0].name.lower(),
        "size": lambda row: row[1],
        "mtime": lambda row: row[2],
        "ext": lambda row: (row[3], row[0].name.lower()),
    }
    if sort_by not in key_map:
        raise ValueError(f"Unsupported sort key '{sort_by}'. Use: name, size, mtime, ext.")

    matches.sort(key=key_map[sort_by], reverse=descending)
    return matches


def main() -> None:
    print("Automated File Manager (type 'help' for commands, 'quit' to exit)")
    while True:
        try:
            raw = input("\nfm> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            break

        if not raw:
            continue
        parts = raw.split()
        cmd, args = parts[0].lower(), parts[1:]

        if cmd in {"quit", "exit"}:
            break
        elif cmd == "help":
            print(
                "Commands:\n"
                "  organize <dir> [--dry-run]\n"
                "  create <file_path>\n"
                "  rename <path> <new_name>\n"
                "  move <dest_dir> <item1> [item2 ...]\n"
                "  copy <dest_dir> <item1> [item2 ...]\n"
                "  delete <item1> [item2 ...]\n"
                "  search <dir> <wildcard> [name|size|mtime|ext] [asc|desc]"
            )
        elif cmd == "organize" and args:
            dry = "--dry-run" in args
            organize_directory(Path(args[0]).expanduser(), dry_run=dry)
        elif cmd == "create" and len(args) == 1:
            content = input("Initial text (optional): ")
            create_file(Path(args[0]).expanduser(), content)
        elif cmd == "rename" and len(args) == 2:
            rename_item(Path(args[0]).expanduser(), args[1])
        elif cmd in {"move", "copy"} and len(args) >= 2:
            dest = Path(args[0]).expanduser()
            items = [Path(p).expanduser() for p in args[1:]]
            batch_transfer(items, dest, move=(cmd == "move"))
        elif cmd == "delete" and args:
            delete_items([Path(p).expanduser() for p in args])
        elif cmd == "search" and len(args) >= 2:
            sort_key = args[2].lower() if len(args) >= 3 else "name"
            desc = (args[3].lower() == "desc") if len(args) >= 4 else False
            results = search_files(Path(args[0]).expanduser(), args[1], sort_key, desc)
            for path, size, mtime, ext in results:
                ts = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M")
                print(f"{format_size(size):>9}  {ts}  {ext or '-':<6}  {path}")
            print(f"Found {len(results)} match(es).")
        else:
            print("Invalid command or arguments. Type 'help' for usage.")


if __name__ == "__main__":
    main()
