import json
from pathlib import Path

import pytest
from conftest import scan, write

from codeatlas import analyzer, cli, discovery, reports


def test_source_and_record_budgets(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    first = write(project, "a.py", "import a\n")
    write(project, "b.py", "def b(): pass\nimport a, c, d")
    write(project, "c.py")
    for name, limit, code in [
        ("MAX_TOTAL_BYTES", first.stat().st_size, "source_limit"),
        ("MAX_RECORDS", 3, "record_limit"),
        ("MAX_QUALIFIED_CHARS", 0, "record_limit"),
    ]:
        output = project.parent / name
        with monkeypatch.context() as patch:
            patch.setattr(analyzer, name, limit)
            assert (
                cli.main(["analyze", str(project), "--output", str(output), "--fail-on-cycles"])
                == 2
            )
        data = json.loads((output / "analysis.json").read_bytes())
        assert not data["complete"] and data["cycles"] == [["a.py"]]
        assert data["diagnostics"][0]["code"] == code
        assert data["diagnostics"][0]["path"] == "b.py"
        assert data["summary"]["failed_files"] == 2
        assert data["summary"]["functions"] == 0
        assert data["modules"][1]["imports"] == []


def test_traversal_budget(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("a", "b", "c"):
        (project / name).mkdir()
    monkeypatch.setattr(discovery, "MAX_ENTRIES", 2)
    result = scan(project)
    assert not result.complete and result.diagnostics[0].code == "entry_limit"


def test_report_limit_rolls_back(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    write(project, "a.py", "import a")
    output = project / "reports"
    note = write(output, "keep.txt", "keep")
    command = ["analyze", str(project), "--output", str(output), "--fail-on-cycles"]
    result = scan(project)
    size = len((reports.mermaid(result) + reports.markdown(result)).encode())
    monkeypatch.setattr(reports, "MAX_REPORT_BYTES", size + 32)
    assert cli.main(command) == 2
    assert "report size" in capsys.readouterr().err
    assert list(output.iterdir()) == [note] and note.read_bytes() == b"keep"
    existing = write(output, "analysis.json", "original")
    assert cli.main(command) == 2
    assert existing.read_bytes() == b"original"
    assert set(output.iterdir()) == {existing, note}


def test_process_boundary(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    command = ["analyze", str(project), "--output", str(project / "reports")]
    for error in (MemoryError, OSError, RuntimeError, KeyboardInterrupt, SystemExit):

        def fail(*args, exc=error):
            raise exc("injected")

        monkeypatch.setattr(cli, "analyze", fail)
        if issubclass(error, Exception):
            assert cli.main(command) == 2
            message = capsys.readouterr().err
            assert message
            if error is RuntimeError:
                assert "Traceback" in message and "RuntimeError" in message
        else:
            with pytest.raises(error):
                cli.main(command)
