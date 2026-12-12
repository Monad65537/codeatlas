"""Subprocess checks against the installed entry points with a clean import path."""

import json
import os
import subprocess
import sys
import sysconfig
from pathlib import Path

from conftest import write

CONSOLE = Path(sysconfig.get_path("scripts")) / (
    "codeatlas.exe" if os.name == "nt" else "codeatlas"
)
SAFE_MODULE = [sys.executable, "-P", "-m", "codeatlas"]


def launch(
    command: list[str],
    project: Path,
    output: Path,
    cwd: Path,
    *args: str,
    warnings: str | None = None,
) -> subprocess.CompletedProcess[bytes]:
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PYTHON")}
    if warnings:
        env["PYTHONWARNINGS"] = warnings
    return subprocess.run(
        [*command, "analyze", project, "--output", output, *args],
        env=env,
        cwd=cwd,
        capture_output=True,
        timeout=20,
    )


def test_installed_entry_points_and_codec(project: Path, tmp_path: Path) -> None:
    marker = tmp_path / "executed"
    payload = f"open({str(marker)!r}, 'w').close()\n"
    write(project, "stringprep.py", payload)
    write(project, "cookie.py", "# -*- coding: idna -*-\nx = 1\n")
    for shadow in ("codec", "argparse"):
        if shadow == "argparse":
            write(project, "argparse.py", payload + "raise SystemExit(0)")
        for cwd in (project, tmp_path):
            for mode, command in [("console", [str(CONSOLE)]), ("module", SAFE_MODULE)]:
                output = tmp_path / f"{shadow}-{cwd == project}-{mode}"
                run = launch(command, project, output, cwd)
                assert run.returncode == 0, run.stderr
                assert not marker.exists()
                data = json.loads((output / "analysis.json").read_bytes())
                assert data["complete"]
                assert {m["path"] for m in data["modules"]} == {
                    p.name for p in project.glob("*.py")
                }
        refused = tmp_path / f"guard-{shadow}"
        run = launch([sys.executable, "-m", "codeatlas"], project, refused, project)
        assert run.returncode == 2 and b"python -P" in run.stderr
        assert not marker.exists() and not refused.exists()


def test_warning_policy(project: Path, tmp_path: Path) -> None:
    write(project, "regex.py", "import re\nPATTERN = re.compile('\\d+')\n")
    outputs = []
    for setting in (None, "error"):
        output = tmp_path / str(setting)
        run = launch(SAFE_MODULE, project, output, project, warnings=setting)
        assert run.returncode == 0 and not run.stderr
        outputs.append({p.name: p.read_bytes() for p in output.iterdir()})
    assert outputs[0] == outputs[1]
    assert json.loads(outputs[0]["analysis.json"])["complete"]


def test_parser_stack_overflow_with_cycle(project: Path, tmp_path: Path) -> None:
    write(project, "evil.py", "-" * 6100 + "1\n")
    write(project, "valid.py", "import valid\ndef kept(): pass")
    for policy in ([], ["--fail-on-cycles"]):
        output = tmp_path / f"reports-{len(policy)}"
        run = launch([str(CONSOLE)], project, output, project, *policy)
        assert run.returncode == 2 and b"Traceback" not in run.stderr
        data = json.loads((output / "analysis.json").read_bytes())
        assert not data["complete"] and data["cycles"] == [["valid.py"]]
        assert data["summary"]["functions"] == data["summary"]["analyzed_files"] == 1
        assert data["diagnostics"][0]["path"] == "evil.py"
        assert data["diagnostics"][0]["code"] in {
            "parser_memory",
            "recursion_error",
            "parse_error",
        }
        assert b"Incomplete" in (output / "report.md").read_bytes()
        assert b"Incomplete" in (output / "dependencies.mmd").read_bytes()
