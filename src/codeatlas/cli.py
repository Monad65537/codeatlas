"""Command-line entry point."""

import argparse
import sys
import traceback
from pathlib import Path

from . import __version__
from .discovery import validate
from .pipeline import analyze
from .reports import write_reports


def _path(value: str) -> Path:
    if not value:
        raise argparse.ArgumentTypeError("expected a nonempty path")
    return Path(value)


def main(argv: list[str] | None = None) -> int:
    try:
        return _run(argv)
    except MemoryError:
        print("codeatlas: insufficient memory", file=sys.stderr)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        message = str(exc).strip() or f"operation failed ({type(exc).__name__})"
        print(f"codeatlas: {message}", file=sys.stderr)
    except Exception:
        # Preserve bug evidence at the process boundary without signaling a policy failure.
        traceback.print_exc()
    return 2


def _run(argv: list[str] | None) -> int:
    parser = argparse.ArgumentParser(
        prog="codeatlas",
        allow_abbrev=False,
        description="Inventory Python source and map local static imports.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(required=True)
    command = commands.add_parser(
        "analyze", allow_abbrev=False, help="analyze Python files and write three reports"
    )
    command.add_argument("project_path", type=_path, metavar="PROJECT_PATH")
    command.add_argument(
        "--output",
        type=_path,
        required=True,
        metavar="OUTPUT_DIR",
        help="directory for new reports (relative to the working directory)",
    )
    command.add_argument(
        "--source-root",
        type=_path,
        action="append",
        default=[],
        metavar="DIR",
        help="project-relative source directory (repeatable)",
    )
    command.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="NAME",
        help="skip directories with this exact name (repeatable)",
    )
    command.add_argument(
        "--fail-on-cycles", action="store_true", help="exit 1 on cycles in a complete analysis"
    )
    args = parser.parse_args(argv)
    scan = validate(args.project_path, args.output, args.source_root, args.exclude)
    result = analyze(scan)
    write_reports(result, scan.output)

    if not result.complete:
        print(
            f"Incomplete analysis ({len(result.diagnostics)} diagnostics). See report.md.",
            file=sys.stderr,
        )
        return 2
    print(
        f"Modules: {len(result.modules)}, local edges: {len(result.edges)}, "
        f"cyclic components: {len(result.cycles)}."
    )
    return int(args.fail_on_cycles and bool(result.cycles))
