"""Validate the scan boundary and inventory regular Python files."""

import os
import stat
from dataclasses import dataclass
from itertools import islice
from pathlib import Path

from .models import Diagnostic, Module

MAX_ENTRIES = 100_000
MAX_FILES = 10_000
EXCLUDED = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        "build",
        "dist",
        "node_modules",
    }
)


def _linked(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _directory(path: Path, *, allow_missing: bool = False) -> Path:
    """Check every component before expanding any filesystem aliases."""
    path = path.absolute()
    for part in (*reversed(path.parents), path):
        try:
            info = part.lstat()
        except FileNotFoundError:
            if allow_missing:
                if ".." in path.relative_to(part.parent).parts:
                    raise ValueError("missing directory before '..' in output") from None
                return part.parent.resolve(strict=True) / path.relative_to(part.parent)
            raise
        if _linked(info) or not stat.S_ISDIR(info.st_mode):
            raise ValueError(f"expected a directory without links: {part}")
    canonical = path.resolve(strict=True)
    if not path.samefile(canonical):
        raise ValueError(f"directory identity changed: {path}")
    return canonical


@dataclass(frozen=True)
class Scan:
    project: Path
    output: Path
    roots: tuple[Path, ...]
    excluded: frozenset[str]
    output_info: os.stat_result | None


def validate(project: Path, output: Path, roots: list[Path], exclude: list[str]) -> Scan:
    project = _directory(project)
    output = _directory(output, allow_missing=True)
    try:
        output_info = output.lstat()
    except FileNotFoundError:
        output_info = None
    if output_info and any(
        os.path.samestat(parent.lstat(), output_info) for parent in (project, *project.parents)
    ):
        raise ValueError("output cannot contain or equal the project")
    if any(name in ("", ".", "..") or "/" in name or "\\" in name for name in exclude):
        raise ValueError("each exclusion must be a single directory name")
    excluded = EXCLUDED.union(exclude)
    selected = set()
    for root in roots:
        if root.anchor or ".." in root.parts:
            raise ValueError("source roots must be project-relative without '..'")
        try:
            directory = _directory(project / root)
        except FileNotFoundError:
            raise FileNotFoundError(f"source root does not exist: {root.as_posix()}") from None
        relative = directory.relative_to(project)
        if excluded.intersection(relative.parts) or directory.is_relative_to(output):
            raise ValueError(f"excluded source root: {root}")
        selected.add(directory)
    ordered = tuple(sorted(selected, key=lambda p: (-len(p.parts), p.as_posix())))
    return Scan(project, output, ordered, excluded, output_info)


def discover(scan: Scan, diagnostics: list[Diagnostic]) -> list[Module]:
    project = scan.project
    pending = [project]
    paths: list[Path] = []
    remaining = MAX_ENTRIES
    unvisited = set(scan.roots)
    while pending:
        directory = pending.pop()
        try:
            unvisited.discard(directory)
            # Path.iterdir may materialize an entire oversized listing before yielding.
            with os.scandir(directory) as listing:
                names = sorted(item.name for item in islice(listing, remaining + 1))
            if len(names) > remaining:
                diagnostics.append(
                    Diagnostic(
                        directory.relative_to(project).as_posix(),
                        "entry_limit",
                        f"Scan exceeds {MAX_ENTRIES} entries",
                    )
                )
                break
            remaining -= len(names)
        except OSError:
            diagnostics.append(
                Diagnostic(
                    directory.relative_to(project).as_posix(),
                    "directory_error",
                    "Cannot list directory",
                )
            )
            continue
        children = []
        for name in names:
            path = directory / name
            inside = not scan.roots or any(path.is_relative_to(root) for root in scan.roots)
            if not inside and not any(root.is_relative_to(path) for root in scan.roots):
                continue
            try:
                info = path.lstat()
            except OSError:
                diagnostics.append(
                    Diagnostic(
                        path.relative_to(project).as_posix(),
                        "stat_error",
                        "Cannot inspect entry",
                    )
                )
                continue
            if _linked(info):
                continue
            if stat.S_ISDIR(info.st_mode):
                if scan.output_info and os.path.samestat(info, scan.output_info):
                    continue
                if path.name not in scan.excluded:
                    children.append(path)
            elif inside and stat.S_ISREG(info.st_mode) and path.name.endswith(".py"):
                if len(paths) == MAX_FILES:
                    diagnostics.append(
                        Diagnostic(".", "file_limit", f"Scan truncated at {MAX_FILES} files")
                    )
                    pending.clear()
                    children.clear()
                    break
                paths.append(path)
        pending.extend(reversed(children))

    for root in sorted(unvisited):
        diagnostics.append(
            Diagnostic(
                root.relative_to(project).as_posix(),
                "root_error",
                "Source root was not visited",
            )
        )

    # Derive package status only from the inventory, never by following a second path.
    files = set(paths)
    roots = scan.roots or (project / "src", project)
    modules = []
    for path in sorted(paths, key=lambda p: p.relative_to(project).as_posix()):
        root = next(root for root in roots if path.is_relative_to(root))
        parts = list(path.relative_to(root).parts)
        is_package = parts[-1] == "__init__.py"
        if is_package:
            parts.pop()
        else:
            parts[-1] = parts[-1][:-3]
        if root / "__init__.py" in files:
            parts.insert(0, root.name)
        relative = path.relative_to(project).as_posix()
        modules.append(Module(relative, ".".join(parts), is_package))
    return modules
