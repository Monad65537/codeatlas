"""Render a single analysis and publish reports without replacing files."""

import json
import os
import stat
from collections.abc import Iterator
from pathlib import Path

from .models import Analysis

MAX_REPORT_BYTES = 32 * 1024 * 1024

LIMITATIONS = (
    "Edges approximate static local imports. Conditional and nested imports count even "
    "when unreachable. Dynamic imports, attribute binding, package side effects and runtime "
    "path changes are outside the model. Standard-library matches are candidates only."
)


def _literal(value: str) -> str:
    # Keep each value inside one Markdown code span, including in GFM tables.
    escaped = json.dumps(value, ensure_ascii=True)
    if value and value == value.strip(" "):
        escaped = escaped[1:-1]
    for char in "`|<>&":
        escaped = escaped.replace(char, f"\\u{ord(char):04x}")
    return f"`{escaped}`"


def _markdown(result: Analysis) -> Iterator[str]:
    status = "Complete" if result.complete else "Incomplete"
    yield f"# CodeAtlas analysis\n\n**Status** — {status}\n\n"
    yield "## Summary\n\n| Metric | Count |\n| --- | ---: |\n"
    for key, count in result.summary.items():
        yield f"| {key.replace('_', ' ').capitalize()} | {count} |\n"
    yield "\n## Modules\n\n| Module | Path | Lines |\n| --- | --- | ---: |\n"
    for module in result.modules:
        count = module.lines if module.lines is not None else "Failed"
        yield f"| {_literal(module.name)} | {_literal(module.path)} | {count} |\n"

    yield "\n## Local dependencies\n\n"
    for edge in result.edges:
        yield f"- {_literal(edge.source)} → {_literal(edge.target)}\n"
    if not result.edges:
        yield "None.\n"
    yield "\n## Cyclic components\n\n"
    for group in result.cycles:
        for i, path in enumerate(group):
            yield ("- " if i == 0 else ", ") + _literal(path)
        yield "\n"
    if not result.cycles:
        yield "None.\n"
    yield "\n## Diagnostics\n\n"
    for diagnostic in result.diagnostics:
        location = _literal(diagnostic.path)
        if diagnostic.line:
            location += f" (line {diagnostic.line})"
        yield f"- {location} — {diagnostic.code} — {_literal(diagnostic.message)}\n"
    if not result.diagnostics:
        yield "None.\n"
    yield f"\n## Limitations\n\n{LIMITATIONS}\n"


def markdown(result: Analysis) -> str:
    return "".join(_markdown(result))


def _label(text: str) -> str:
    return "".join(
        char if char.isascii() and (char.isalnum() or char in "_./-") else f"~{ord(char):04X}~"
        for char in text
    )


def _mermaid(result: Analysis) -> Iterator[str]:
    yield "flowchart TD\n"
    if not result.complete:
        yield "    %% Incomplete analysis\n"
    ids = {}
    for position, module in enumerate(result.modules):
        node = f"n{position}"
        ids[module.path] = node
        yield f'    {node}["{_label(module.name)} ({_label(module.path)})"]\n'
    for edge in result.edges:
        yield f"    {ids[edge.source]} --> {ids[edge.target]}\n"


def mermaid(result: Analysis) -> str:
    return "".join(_mermaid(result))


def _json(result: Analysis) -> Iterator[str]:
    # Encode one dataclass at a time without a deep copy of the graph.
    yield from json.JSONEncoder(indent=2, default=vars).iterencode(result)
    yield "\n"


def write_reports(result: Analysis, output: Path) -> None:
    reports = {
        "dependencies.mmd": _mermaid(result),
        "report.md": _markdown(result),
        "analysis.json": _json(result),
    }
    remaining = MAX_REPORT_BYTES
    output.mkdir(parents=True, exist_ok=True)
    created: list[tuple[Path, os.stat_result]] = []
    try:
        # All writers claim the same first file exclusively. Write JSON last.
        for name, chunks in reports.items():
            destination = output / name
            with destination.open("xb") as stream:
                created.append((destination, os.fstat(stream.fileno())))
                for chunk in chunks:
                    data = chunk.encode("utf-8")
                    if len(data) > remaining:
                        raise ValueError(
                            f"Combined report size exceeds {MAX_REPORT_BYTES} bytes"
                        )
                    remaining -= len(data)
                    stream.write(data)
    except BaseException:
        for destination, original in reversed(created):
            try:
                current = destination.lstat()
                if stat.S_ISREG(current.st_mode) and os.path.samestat(current, original):
                    destination.unlink()
            except FileNotFoundError:
                continue
        raise
