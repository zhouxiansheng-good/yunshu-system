"""Read-only workspace path inventories and advisory task comparisons."""
from __future__ import annotations

import os
from pathlib import Path, PurePosixPath
import stat


MAX_ENTRIES = 100_000
REPORT_LIMIT = 100


def _is_link(info: os.stat_result) -> bool:
    # Windows directory junctions and other reparse points can redirect traversal.
    reparse_point = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x0400)
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & reparse_point
    )


def scan(root: Path) -> dict:
    """List project paths, including ignored files, with explicit scan failures."""
    root = Path(root)
    files, directories, issues = [], [], []
    pending = [(root, "")]
    seen = 0

    def result():
        return {
            "files": sorted(files),
            "directories": sorted(directories),
            "issues": sorted(issues, key=lambda issue: (issue["path"], issue["reason"])),
        }

    while pending:
        directory, relative = pending.pop()
        try:
            current = directory.lstat()
            if _is_link(current) or not stat.S_ISDIR(current.st_mode):
                issues.append({"path": relative or ".", "reason": "目录扫描前已变化"})
                continue
            with os.scandir(directory) as entries:
                for entry in entries:
                    name = entry.name.casefold()
                    if name == ".git" or (not relative and name == ".yunshu"):
                        continue
                    entry_path = f"{relative}/{entry.name}" if relative else entry.name
                    if seen == MAX_ENTRIES:
                        return {
                            "files": [],
                            "directories": [],
                            "issues": [{"path": ".", "reason": f"超过 {MAX_ENTRIES} 条工作区路径的扫描上限"}],
                        }
                    seen += 1
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except OSError as error:
                        issues.append({"path": entry_path, "reason": str(error)})
                        continue
                    if stat.S_ISDIR(info.st_mode) and not _is_link(info):
                        directories.append(entry_path)
                        pending.append((Path(entry.path), entry_path))
                    else:
                        # Keep links themselves visible as entries when they are added.
                        files.append(entry_path)
        except OSError as error:
            issues.append({"path": relative or ".", "reason": str(error)})
    return result()


def compare(before: dict, after: dict, planned: list[str]) -> dict:
    """Compare path presence and report newly observed entries by plan coverage."""
    planned_paths = set(planned)
    allowed_directories = planned_paths | {
        parent.as_posix()
        for name in planned_paths
        for parent in PurePosixPath(name).parents
        if parent != PurePosixPath(".")
    }
    added_files = set(after["files"]) - set(before["files"])
    added_directories = set(after["directories"]) - set(before["directories"])
    removed = set(before["files"]) - set(after["files"])
    removed.update(set(before["directories"]) - set(after["directories"]))
    planned_added = sorted(
        (added_files & planned_paths) | (added_directories & allowed_directories)
    )
    unplanned_added = sorted(
        (added_files - planned_paths) | (added_directories - allowed_directories)
    )
    issues = [
        {**issue, "scan": stage}
        for stage, inventory in (("before", before), ("after", after))
        for issue in inventory["issues"]
    ]
    state = "incomplete" if issues else "review" if unplanned_added or removed else "clean"
    # Incomplete inventories cannot establish that a path was added or removed.
    samples = {
        "planned_added": [] if issues else planned_added,
        "unplanned_added": [] if issues else unplanned_added,
        "removed": [] if issues else sorted(removed),
        "issues": issues,
    }
    return {
        "state": state,
        **{kind: values[:REPORT_LIMIT] for kind, values in samples.items()},
        "counts": {kind: len(values) for kind, values in samples.items()},
    }
