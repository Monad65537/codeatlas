import json
import re
from pathlib import Path

import pytest
from conftest import write

from codeatlas import cli
from codeatlas.cli import main

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/sample_project"
REPORTS = {"analysis.json", "report.md", "dependencies.mmd"}


def test_empty_operational_error(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail(*args: object) -> None:
        raise RecursionError

    monkeypatch.setattr(cli, "analyze", fail)
    assert run(project, project / "out", "--fail-on-cycles") == 2
    assert capsys.readouterr().err == "codeatlas: operation failed (RecursionError)\n"


def test_missing_source_root(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = project / "out"
    assert run(project, out, "--source-root", "missing/nested") == 2
    assert capsys.readouterr().err == "codeatlas: source root does not exist: missing/nested\n"
    assert not out.exists()


def run(root: Path, output: Path, *args: str) -> int:
    return main(["analyze", str(root), "--output", str(output), *args])


def test_example_and_reproducibility(tmp_path: Path) -> None:
    output = tmp_path / "one"
    other = tmp_path / "two"
    assert run(EXAMPLE, output) == 0
    assert run(EXAMPLE, other, "--fail-on-cycles") == 1
    assert {p.name for p in output.iterdir()} == REPORTS
    for name in REPORTS:
        content = (output / name).read_bytes()
        assert content == (other / name).read_bytes()
        assert b"\r" not in content and content.endswith(b"\n")
        assert str(EXAMPLE).encode() not in content
    data = json.loads((output / "analysis.json").read_bytes())
    assert data["complete"]
    assert data["schema_version"] == 1 and data["tool_version"] == "0.1.0"
    assert data["summary"] == {
        "discovered_files": 4,
        "analyzed_files": 4,
        "failed_files": 0,
        "modules": 4,
        "functions": 3,
        "methods": 1,
        "classes": 1,
        "async_declarations": 1,
        "physical_lines": 35,
        "local_edges": 3,
        "cyclic_components": 1,
    }
    assert data["cycles"] == [["parcels/rates.py", "parcels/service.py"]]
    md = (output / "report.md").read_text(encoding="utf-8")
    graph = (output / "dependencies.mmd").read_text(encoding="utf-8")
    readme = (EXAMPLE.parents[1] / "README.md").read_text(encoding="utf-8")
    assert readme.split("```mermaid\n", 1)[1].split("```", 1)[0] == graph
    assert "Complete" in md
    for metric, value in data["summary"].items():
        assert f"| {metric.replace('_', ' ').capitalize()} | {value} |" in md
    assert "- `parcels/rates.py`, `parcels/service.py`" in md
    nodes = {}
    for index, module in enumerate(data["modules"]):
        path = module["path"]
        nodes[path] = f"n{index}"
        assert f'    n{index}["{module["name"]} ({path})"]' in graph
        assert f"| `{module['name']}` | `{path}` | {module['lines']} |" in md
    assert graph.count(" --> ") == md.count(" → ") == len(data["edges"])
    for edge in data["edges"]:
        source, target = edge["source"], edge["target"]
        assert f"{nodes[source]} --> {nodes[target]}" in graph
        assert f"- `{source}` → `{target}`" in md
        assert "units.py" not in (source + target)


def test_scope_and_output_exclusion(project: Path) -> None:
    write(project, "a/start.py", "import end")
    write(project, "b/end.py")
    for name in ["a/excluded", "b/generated", "b/output", "c"]:
        write(project, name + "/bad.py", "!")
    output = project / "b/output"
    assert (
        run(
            project,
            output,
            "--source-root",
            "a",
            "--source-root",
            "b",
            "--exclude",
            "excluded",
            "--exclude",
            "generated",
            "--fail-on-cycles",
        )
        == 0
    )
    data = json.loads((output / "analysis.json").read_bytes())
    assert data["summary"]["modules"] == 2 and data["summary"]["local_edges"] == 1
    assert (output / "bad.py").read_bytes() == b"!"


def test_never_executes(project: Path) -> None:
    marker = project / "executed"
    write(project, "trap.py", f"open({str(marker)!r}, 'w').close()\nraise SystemExit()")
    write(project, "client.py", "import trap")
    assert run(project, project / "out") == 0
    assert not marker.exists()


def test_incomplete_beats_cycle_policy(project: Path) -> None:
    write(project, "a.py", "import a")
    write(project, "b.py", "!")
    output = project / "out"
    assert run(project, output, "--fail-on-cycles") == 2
    data = json.loads((output / "analysis.json").read_bytes())
    assert not data["complete"] and data["cycles"] == [["a.py"]]
    assert data["diagnostics"][0]["path"] == "b.py"
    assert "Incomplete" in (output / "report.md").read_text(encoding="utf-8")
    assert "Incomplete" in (output / "dependencies.mmd").read_text(encoding="utf-8")


@pytest.mark.parametrize("name", sorted(REPORTS))
def test_existing_report_rolls_back(project: Path, name: str) -> None:
    output = project / "out"
    existing = write(output, name, "preserve")
    assert run(project, output) == 2
    assert list(output.iterdir()) == [existing]
    assert existing.read_bytes() == b"preserve"


def test_invalid_paths(project: Path) -> None:
    output = project / "out"
    file = write(project, "x.py")
    assert run(project, project) == run(project, project.parent) == 2
    assert run(file, output) == run(project / "missing", output) == 2
    assert run(project, file) == 2
    for root in ["..", "missing", str(project), "x.py"]:
        assert run(project, output, "--source-root", root) == 2
    assert run(project, output, "--exclude", "foo/bar") == 2
    assert not output.exists()


@pytest.mark.parametrize("args", [[], ["analyze", "."], ["analyze", "", "--output", "out"]])
def test_argument_errors(args: list[str]) -> None:
    with pytest.raises(SystemExit) as error:
        main(args)
    assert error.value.code == 2


def test_escaping(project: Path) -> None:
    name = "bad`[link](url)%%{init}%%#é.py"
    write(project, name)
    output = project / "out"
    assert run(project, output) == 0
    data = json.loads((output / "analysis.json").read_bytes())
    assert data["modules"][0]["path"] == name
    md = (output / "report.md").read_text(encoding="utf-8")
    assert "bad\\u0060" in md and name not in md
    graph = (output / "dependencies.mmd").read_text(encoding="utf-8")
    assert "%%" not in graph
    assert re.fullmatch(r'flowchart TD\n    n0\["[a-zA-Z0-9./~ ()]+"\]\n', graph)


def test_empty_and_padded_labels(project: Path) -> None:
    write(project, ".py")
    write(project, " padded .py")
    output = project / "out"
    assert run(project, output) == 0
    report = (output / "report.md").read_text(encoding="utf-8")
    assert '`""`' in report and '`" padded "`' in report
